using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Les routes des marchands, en mode Commerce, telles que le monde les sert (`/commerce`) : un ruban par tronçon, d'autant plus large qu'il y passe de florins en un mois ;
    // doré quand une de ses marchandises laisse un péage au joueur, brun sinon ; en tirets par mer. Les dorées passent devant. À chaque étape, une pastille couvre le joint des
    // rubans. La largeur se compte en pixels et se fait au dessin (`RouteMarchande.shader`) : la vue s'approche et s'éloigne sans que rien ne se refasse ici.
    public sealed class RoutesDesMarchands
    {
        public const string RACINE = "Routes des marchands", CHEZ_VOUS = "Routes qui vous paient", AILLEURS = "Routes d'ailleurs", SHADER = "Forge/RouteMarchande";
        // Un tronçon où passent `FLORINS_PLEINS` florins par mois a la plus grande largeur, un autre la racine de sa part : la surface du trait dit la somme.
        public const float FLORINS_PLEINS = 40000f, LARGEUR_MIN_PX = 2.4f, LARGEUR_MAX_PX = 10f, SAILLIE_DE_L_ETAPE_PX = 1.4f;
        // Le ruban se coupe assez court pour suivre le sol ; en mer, assez pour qu'une ligne tourne sans angle.
        const float PAS_A_TERRE_KM = 3f, PAS_EN_MER_KM = 10f; const int PANS = 14;
        public static float Largeur(double florins) => Mathf.Clamp(LARGEUR_MAX_PX * Mathf.Sqrt((float)Math.Max(0, florins) / FLORINS_PLEINS), LARGEUR_MIN_PX, LARGEUR_MAX_PX);
        public static Color Doree => SocleInterface.Couleur("or-clair"); public static Color Brune => Color.Lerp(SocleInterface.Couleur("secondaire"), SocleInterface.Couleur("papier"), .18f);

        // Les routes d'une même teinte, d'un seul maillage.
        sealed class Nappe { internal MeshRenderer Rendu; internal Mesh Maillage; internal Material Matiere; internal int Troncons; }
        readonly CarteDessinee carte; Transform racine; Nappe chezVous, ailleurs; bool montrees;
        readonly List<Vector3> sommets = new List<Vector3>(), travers = new List<Vector3>(); readonly List<Vector4> places = new List<Vector4>(); readonly List<int> triangles = new List<int>();

        public RoutesDesMarchands(CarteDessinee carte) { this.carte = carte; }
        // Les tronçons dessinés, ceux qui paient et les autres ; ce qui se dessine se montre-t-il.
        public (int chezVous, int ailleurs) Dessinees => racine == null ? (0, 0) : (chezVous.Troncons, ailleurs.Troncons);
        public bool Montrees => racine != null && racine.gameObject.activeSelf;
        public MeshRenderer Rendu(bool sienne) => racine == null ? null : (sienne ? chezVous : ailleurs).Rendu;

        public void Montrer(bool oui) { montrees = oui; if (racine != null && racine.gameObject.activeSelf != oui) racine.gameObject.SetActive(oui); }

        // Refait les rubans d'après ce que le monde sert ; un point hors de toute carte posée ne se dessine pas.
        public void Poser(CommerceLu lu)
        {
            if (carte.PositionSurLaCarte(default, 0f) == null) return;
            if (racine == null)
            {
                racine = new GameObject(RACINE).transform; racine.SetParent(carte.transform, false); racine.gameObject.SetActive(montrees);
                // Les dorées une file après les autres : elles passent devant leur bord et leur couleur.
                ailleurs = Nouvelle(AILLEURS, Brune, 0); chezVous = Nouvelle(CHEZ_VOUS, Doree, 1);
            }
            Tirer(ailleurs, lu.Troncons.Where(t => !t.ChezVous).ToList()); Tirer(chezVous, lu.Troncons.Where(t => t.ChezVous).ToList());
        }

        Nappe Nouvelle(string nom, Color teinte, int file)
        {
            Shader dessin = Resources.Load<Shader>(SHADER); var n = new Nappe { Maillage = new Mesh { name = nom, indexFormat = IndexFormat.UInt32 }, Matiere = new Material(dessin) { name = nom, color = teinte } }; n.Maillage.MarkDynamic(); n.Matiere.renderQueue = dessin.renderQueue + file; n.Matiere.SetColor("_Encre", SocleInterface.Couleur("encre"));
            var objet = new GameObject(nom, typeof(MeshFilter), typeof(MeshRenderer)); objet.transform.SetParent(racine, false); objet.GetComponent<MeshFilter>().sharedMesh = n.Maillage; n.Rendu = objet.GetComponent<MeshRenderer>(); n.Rendu.sharedMaterial = n.Matiere; n.Rendu.shadowCastingMode = ShadowCastingMode.Off; n.Rendu.receiveShadows = false; return n;
        }

        void Tirer(Nappe nappe, IReadOnlyList<TronconDuCommerce> troncons)
        {
            sommets.Clear(); travers.Clear(); places.Clear(); triangles.Clear(); var etapes = new Dictionary<long, (Vector2 ici, float demi)>();
            foreach (var t in troncons)
            {
                var points = t.Points.Select(p => carte.PositionSurLaCarte(p, 0f).Value).Select(p => new Vector2(p.x, p.z)).ToList(); float demi = Largeur(t.Florins) / 2f; Ruban(t.Mer ? Tourner(points) : Couper(points), demi, t.Mer);
                foreach (var (terre, ici) in new[] { (t.De, points[0]), (t.A, points[points.Count - 1]) }) if (!etapes.TryGetValue(terre, out var deja) || deja.demi < demi) etapes[terre] = (ici, demi);
            }
            foreach (var e in etapes.Values) Pastille(e.ici, e.demi + SAILLIE_DE_L_ETAPE_PX);
            var m = nappe.Maillage; m.Clear(); m.SetVertices(sommets); m.SetNormals(travers); m.SetUVs(0, places); m.SetTriangles(triangles, 0);
            // Le dessin écarte et relève chaque sommet : les bornes en tiennent compte.
            m.RecalculateBounds(); var bornes = m.bounds; bornes.Expand(new Vector3(100f, 60f, 100f)); m.bounds = bornes; nappe.Troncons = troncons.Count; nappe.Rendu.enabled = troncons.Count > 0;
        }

        // Une ligne droite, coupée à pas égaux.
        static List<Vector2> Couper(IReadOnlyList<Vector2> points)
        {
            var coupee = new List<Vector2> { points[0] }; for (int k = 1; k < points.Count; k++) { int n = Mathf.Max(1, Mathf.CeilToInt(Vector2.Distance(points[k - 1], points[k]) / PAS_A_TERRE_KM)); for (int i = 1; i <= n; i++) coupee.Add(Vector2.Lerp(points[k - 1], points[k], i / (float)n)); }
            return coupee;
        }
        // Une ligne de mer passe par chacun de ses points et tourne peu à peu de l'un à l'autre (Catmull-Rom centripète, qui ne fait pas de boucle).
        public static List<Vector2> Tourner(IReadOnlyList<Vector2> points)
        {
            var courbe = new List<Vector2> { points[0] };
            for (int k = 1; k < points.Count; k++)
            {
                Vector2 b = points[k - 1], c = points[k], a = k > 1 ? points[k - 2] : 2f * b - c, d = k + 1 < points.Count ? points[k + 1] : 2f * c - b; int n = Mathf.Max(1, Mathf.CeilToInt(Vector2.Distance(b, c) / PAS_EN_MER_KM));
                float t1 = Mathf.Sqrt(Mathf.Max(Vector2.Distance(a, b), 1e-3f)), t2 = t1 + Mathf.Sqrt(Mathf.Max(Vector2.Distance(b, c), 1e-3f)), t3 = t2 + Mathf.Sqrt(Mathf.Max(Vector2.Distance(c, d), 1e-3f));
                for (int i = 1; i <= n; i++)
                {
                    float t = Mathf.Lerp(t1, t2, i / (float)n); Vector2 a1 = Vector2.LerpUnclamped(a, b, t / t1), a2 = Vector2.LerpUnclamped(b, c, (t - t1) / (t2 - t1)), a3 = Vector2.LerpUnclamped(c, d, (t - t2) / (t3 - t2));
                    courbe.Add(i == n ? c : Vector2.LerpUnclamped(Vector2.LerpUnclamped(a1, a2, t / t2), Vector2.LerpUnclamped(a2, a3, (t - t1) / (t3 - t1)), (t - t1) / (t2 - t1)));
                }
            }
            return courbe;
        }

        void Ruban(IReadOnlyList<Vector2> points, float demi, bool mer)
        {
            float fait = 0f; int premier = sommets.Count;
            for (int k = 0; k < points.Count; k++)
            {
                Vector2 avant = k > 0 ? (points[k] - points[k - 1]).normalized : (points[1] - points[0]).normalized, apres = k + 1 < points.Count ? (points[k + 1] - points[k]).normalized : avant, sens = (avant + apres).normalized; if (sens == Vector2.zero) sens = avant;
                // Dans un tournant, le travers s'allonge pour que le ruban garde sa largeur.
                float large = 1f / Mathf.Max(.6f, Vector2.Dot(sens, avant)); var t = new Vector3(sens.y, 0f, -sens.x) * large; if (k > 0) fait += Vector2.Distance(points[k - 1], points[k]);
                foreach (float cote in new[] { -1f, 1f }) { sommets.Add(new Vector3(points[k].x, 0f, points[k].y)); travers.Add(cote * t); places.Add(new Vector4(cote, fait, demi, mer ? 1f : 0f)); }
                if (k == 0) continue; int i = premier + 2 * k; triangles.Add(i - 2); triangles.Add(i); triangles.Add(i - 1); triangles.Add(i - 1); triangles.Add(i); triangles.Add(i + 1);
            }
        }
        void Pastille(Vector2 ici, float rayon)
        {
            int centre = sommets.Count; var place = new Vector3(ici.x, 0f, ici.y); sommets.Add(place); travers.Add(Vector3.zero); places.Add(new Vector4(0f, 0f, rayon, 0f));
            for (int k = 0; k < PANS; k++)
            {
                float angle = 2f * Mathf.PI * k / PANS; sommets.Add(place); travers.Add(new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle))); places.Add(new Vector4(1f, 0f, rayon, 0f));
                triangles.Add(centre); triangles.Add(centre + 1 + (k + 1) % PANS); triangles.Add(centre + 1 + k);
            }
        }

        public void Detruire()
        {
            if (racine == null) return; foreach (var n in new[] { chezVous, ailleurs }) { Pieces.Detruire(n.Maillage); Pieces.Detruire(n.Matiere); }
            Pieces.Detruire(racine.gameObject); racine = null; chezVous = ailleurs = null;
        }
    }

    // Les foires sur la carte du commerce : une enseigne plantée sur chacune, de la même taille à toute distance, assez haute pour laisser voir la ville dessous. Deux qui se
    // toucheraient de loin n'en montrent qu'une, celle où passe le plus de marchandises. Un nom de la carte ne s'écrit pas dessus.
    public sealed class SignesDesFoires
    {
        public const string NOM = "Foire", ICONE = "Commerce/foire"; public const float COTE = 24, DESSIN = 18, AU_DESSUS = 44, MAT = 3;
        sealed class Signe { internal RectTransform Cadre, Mat; internal RawImage Icone; }
        readonly List<Signe> signes = new List<Signe>(); readonly List<PointCarte> foires = new List<PointCarte>(); readonly List<Rect> montrees = new List<Rect>();
        // Leurs places à la dernière image, en pixels de l'écran.
        public IReadOnlyList<Rect> Places => montrees;
        public int Servies => foires.Count;

        public void Lire(CommerceLu lu) { foires.Clear(); if (lu != null) foires.AddRange(lu.Terres.Where(t => t.Foire != null).OrderByDescending(t => t.Florins).ThenBy(t => t.CellId).Select(t => t.Foire.Value)); }

        // `k` : la taille de l'écran rapportée à celle de référence ; `prises` : les places déjà tenues à l'écran, où chacune ajoute la sienne.
        internal void Poser(Func<Transform> toile, CarteDessinee carte, float k, List<Rect> prises)
        {
            montrees.Clear(); var camera = carte.camera; Rect ecran = camera.pixelRect;
            foreach (var foire in foires)
            {
                if (!(carte.PositionSurLaCarte(foire, 0f) is Vector3 sol)) continue; Vector3 ici = camera.WorldToScreenPoint(carte.transform.TransformPoint(sol)); if (ici.z <= camera.nearClipPlane) continue;
                var place = new Rect(Mathf.Round(ici.x - COTE * k / 2f), Mathf.Round(ici.y + AU_DESSUS * k), COTE * k, COTE * k); if (!ecran.Overlaps(place) || Couverte(place, prises)) continue;
                Signe s = Prendre(toile, montrees.Count); s.Cadre.anchoredPosition = place.center - ecran.min; s.Cadre.sizeDelta = place.size; s.Icone.rectTransform.sizeDelta = new Vector2(DESSIN * k, DESSIN * k); s.Mat.sizeDelta = new Vector2(MAT * k, AU_DESSUS * k); montrees.Add(place); prises.Add(place);
            }
            for (int i = montrees.Count; i < signes.Count; i++) if (signes[i].Cadre.gameObject.activeSelf) signes[i].Cadre.gameObject.SetActive(false);
        }
        static bool Couverte(Rect place, List<Rect> prises) { for (int i = 0; i < prises.Count; i++) if (prises[i].Overlaps(place)) return true; return false; }
        Signe Prendre(Func<Transform> toile, int i)
        {
            if (i == signes.Count)
            {
                var s = new Signe { Cadre = SocleInterface.Cadre(toile(), NOM, 0, 0, 0, 0) }; s.Cadre.anchorMin = s.Cadre.anchorMax = Vector2.zero; s.Cadre.pivot = Pieces.CENTRE; Pieces.Habiller(s.Cadre, Plaque.Infobulle).raycastTarget = false;
                s.Mat = SocleInterface.Cadre(s.Cadre, "Mât", 0, 0, 0, 0); s.Mat.anchorMin = s.Mat.anchorMax = new Vector2(.5f, 0f); s.Mat.pivot = new Vector2(.5f, 1f); s.Mat.anchoredPosition = Vector2.zero; var bois = s.Mat.gameObject.AddComponent<Image>(); bois.color = SocleInterface.Couleur("bois-brule"); bois.raycastTarget = false;
                s.Icone = SocleInterface.Icone(s.Cadre, ICONE, 0, 0, DESSIN); s.Icone.raycastTarget = false; s.Icone.rectTransform.anchorMin = s.Icone.rectTransform.anchorMax = s.Icone.rectTransform.pivot = Pieces.CENTRE; s.Icone.rectTransform.anchoredPosition = Vector2.zero; signes.Add(s);
            }
            if (!signes[i].Cadre.gameObject.activeSelf) signes[i].Cadre.gameObject.SetActive(true); return signes[i];
        }
    }
}
