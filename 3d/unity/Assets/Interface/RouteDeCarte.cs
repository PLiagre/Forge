using System.Collections.Generic;
using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Interface
{
    // Un trait fléché sur la carte, celui d'une marche ou d'un envoi de grain : sa couleur bordée d'encre et sa pointe au bout, drapées sur le sol. Il garde la même largeur à
    // l'écran à toute distance, part du bord de ce qui l'envoie et s'arrête au bord du signe de son but, pour ne cacher ni l'un ni l'autre. Un dessin seulement : ses points sont
    // ceux que le monde sert.
    public sealed class RouteDeCarte
    {
        // L'encre de chaque côté du trait, en pixels, et au plus en largeurs de trait ; la demi-largeur et la longueur de la pointe, en largeurs de trait.
        public const float BORD_PX = 1.5f, PART_DU_BORD = .3f, DEMI_POINTE = 1.5f, LONGUEUR_DE_POINTE = 2.8f;
        // Tant que l'échelle de la vue ne change pas de plus que cette part, le ruban reste celui qui est posé.
        const float JEU = .02f;

        public readonly Transform Objet;
        // Le chemin couvert, du départ du trait au bout de la pointe, compté le long de la route ; la largeur du trait sans son bord ; en km.
        public float Debut { get; private set; }
        public float Fin { get; private set; }
        public float Largeur { get; private set; }
        public bool Montree => points.Count > 1;
        public float Longueur => faits.Count > 0 ? faits[faits.Count - 1] : 0f;

        // La largeur du trait, en pixels, et celle qu'il ne passe jamais sur le sol, en km : avec elle, il s'amincit quand la vue s'éloigne.
        public float LargeurPx, AuPlusKm = float.PositiveInfinity;

        readonly CarteDessinee carte; readonly Mesh maillage; readonly MeshRenderer rendu; readonly float hauteur, avantPx, apresPx; readonly Color32 encre; static readonly Color32 TEINTE = new Color32(255, 255, 255, 255);
        // Les points de la route en local de la carte, et le chemin fait jusqu'à chacun ; l'origine de l'objet qui porte le ruban ; ce qu'un pixel couvrait de km quand le ruban a été fait.
        readonly List<Vector2> points = new List<Vector2>(); readonly List<float> faits = new List<float>(); Vector3 racine; float kmPose;
        readonly List<Vector3> sommets = new List<Vector3>(), normales = new List<Vector3>(); readonly List<Color32> couleurs = new List<Color32>(); readonly List<int> triangles = new List<int>();

        // `avantPx` : le rayon de l'armée d'où elle part ; `apresPx` : celui du signe où elle finit, en pixels.
        public RouteDeCarte(CarteDessinee carte, Transform parent, string nom, float hauteur, float largeurPx, float avantPx, float apresPx, Color encre)
        {
            this.carte = carte; this.hauteur = hauteur; LargeurPx = largeurPx; this.avantPx = avantPx; this.apresPx = apresPx; encre.a = 0f; this.encre = encre;
            var objet = new GameObject(nom, typeof(MeshFilter), typeof(MeshRenderer)); Objet = objet.transform; Objet.SetParent(parent, false); maillage = new Mesh { name = nom }; maillage.MarkDynamic(); objet.GetComponent<MeshFilter>().sharedMesh = maillage;
            rendu = objet.GetComponent<MeshRenderer>(); rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.receiveShadows = false; rendu.enabled = false;
        }
        // Le maillage est à elle : qui retire l'objet le détruit aussi.
        public Mesh Maillage => maillage;

        // La route passe par ces points, en local de la carte, de l'armée à son but ; rien ne se dessine avec moins de deux points distincts.
        public void Poser(Vector3 origine, IEnumerable<Vector3> chemin, Material matiere)
        {
            racine = origine; points.Clear(); faits.Clear(); kmPose = 0f; rendu.sharedMaterial = matiere;
            foreach (var p in chemin)
            {
                var ici = new Vector2(p.x, p.z); float pas = points.Count == 0 ? 0f : Vector2.Distance(points[points.Count - 1], ici); if (points.Count > 0 && pas < 1e-3f) continue;
                faits.Add(Longueur + pas); points.Add(ici);
            }
            if (!Montree) Retirer();
        }
        public void Retirer() { points.Clear(); faits.Clear(); maillage.Clear(); rendu.enabled = false; Debut = Fin = Largeur = 0f; }

        // Ce qui l'envoie se tient là, en local de la carte : son premier point y va, et les autres restent où le monde les sert.
        public void Partir(Vector2 depuis)
        {
            if (!Montree || (points[0] - depuis).sqrMagnitude < 1e-6f) return; points[0] = depuis; kmPose = 0f;
            for (int k = 1; k < points.Count; k++) faits[k] = faits[k - 1] + Vector2.Distance(points[k - 1], points[k]);
        }

        // Le point à ce chemin du départ.
        public Vector2 Point(float fait)
        {
            int k = 1; while (k < points.Count - 1 && faits[k] < fait) k++;
            return Vector2.Lerp(points[k - 1], points[k], Mathf.InverseLerp(faits[k - 1], faits[k], fait));
        }

        // Le ruban se refait quand la vue s'approche ou s'éloigne : sa largeur se compte en pixels. `avantKm`, `apresKm` : ce que couvrent du sol ce qui l'envoie et ce qui
        // est dessiné à son but, quand c'est plus que leurs signes.
        public void Suivre(Camera camera, float avantKm = 0f, float apresKm = 0f)
        {
            if (!Montree || camera == null) return; float km = FormesDeCarte.KmParPixel(camera, carte.transform.TransformPoint(carte.SurLeSol(points[0].x, points[0].y, hauteur)));
            if (km <= 0f || kmPose > 0f && Mathf.Abs(km / kmPose - 1f) < JEU) return; kmPose = km; Refaire(km, Mathf.Max(avantPx * km, avantKm), Mathf.Max(apresPx * km, apresKm));
        }

        void Refaire(float km, float avant, float apres)
        {
            float trait = Mathf.Min(LargeurPx * km, AuPlusKm), demi = trait / 2f, bord = Mathf.Min(BORD_PX * km, PART_DU_BORD * trait), pointe = LONGUEUR_DE_POINTE * trait, large = DEMI_POINTE * trait; float debut = avant, fin = Longueur - apres;
            // Une route plus courte à l'écran que sa pointe n'est plus que sa pointe, au milieu.
            if (fin - debut < pointe) { float milieu = Mathf.Clamp((debut + fin) / 2f, 0f, Longueur); pointe = Mathf.Min(pointe, Longueur); debut = Mathf.Clamp(milieu - pointe / 2f, 0f, Longueur - pointe); fin = debut + pointe; }
            Debut = debut; Fin = fin; Largeur = trait; sommets.Clear(); normales.Clear(); couleurs.Clear(); triangles.Clear();
            // Le bord suit la pointe à la même épaisseur sur ses trois côtés.
            float cote = Mathf.Sqrt(large * large + pointe * pointe), basDeLaPointe = fin - pointe, bout = bord * cote / large, plein = large + bord * cote / pointe, evase = plein + bord * large / pointe;
            Bande(debut - bord, debut, 0f, 0f, demi + bord, demi + bord, demi); Bande(debut, basDeLaPointe - bord, demi, demi, demi + bord, demi + bord, demi); Bande(basDeLaPointe - bord, basDeLaPointe, demi, demi, evase, plein, demi);
            Bande(basDeLaPointe, fin, large, 0f, plein, bord * cote / pointe, demi); Bande(fin, fin + bout, 0f, 0f, bord * cote / pointe, 0f, demi);
            maillage.Clear(); maillage.SetVertices(sommets); maillage.SetNormals(normales); maillage.SetColors(couleurs); maillage.SetTriangles(triangles, 0); maillage.RecalculateBounds(); rendu.enabled = true;
        }

        // Une bande du ruban, d'un chemin à l'autre : au milieu la couleur sur `dedans` de chaque côté, puis l'encre jusqu'à `dehors`. Elle se coupe assez court pour suivre le sol, et de part
        // et d'autre d'un tournant pour l'arrondir.
        void Bande(float de, float vers, float dedansDe, float dedansVers, float dehorsDe, float dehorsVers, float rayon)
        {
            if (vers - de < 1e-4f) return; var coupes = new List<float> { de, vers }; int pas = Mathf.CeilToInt((vers - de) / CarteDessinee.PAS_DU_DRAPE_KM); for (int k = 1; k < pas; k++) coupes.Add(Mathf.Lerp(de, vers, k / (float)pas));
            for (int k = 1; k < points.Count - 1; k++) foreach (float ici in new[] { faits[k] - rayon, faits[k], faits[k] + rayon }) if (ici > de && ici < vers) coupes.Add(ici);
            coupes.Sort(); int colonnes = Mathf.Max(1, Mathf.CeilToInt(2f * Mathf.Max(dedansDe, dedansVers) / CarteDessinee.PAS_DU_DRAPE_KM));
            for (int k = 1; k < coupes.Count; k++)
            {
                float a = coupes[k - 1], b = coupes[k], ta = Mathf.InverseLerp(de, vers, a), tb = Mathf.InverseLerp(de, vers, b), da = Mathf.Lerp(dedansDe, dedansVers, ta), db = Mathf.Lerp(dedansDe, dedansVers, tb), fa = Mathf.Lerp(dehorsDe, dehorsVers, ta), fb = Mathf.Lerp(dehorsDe, dehorsVers, tb);
                Vector2 pa = Centre(a), pb = Centre(b), na = Travers(a, rayon), nb = Travers(b, rayon); Pan(pa, na, pb, nb, -fa, -da, -fb, -db, encre); Pan(pa, na, pb, nb, da, fa, db, fb, encre);
                if (da > 0f || db > 0f) for (int c = 0; c < colonnes; c++) { float g = c / (float)colonnes * 2f - 1f, d = (c + 1) / (float)colonnes * 2f - 1f; Pan(pa, na, pb, nb, g * da, d * da, g * db, d * db, TEINTE); }
            }
        }
        // Le centre du ruban, prolongé tout droit avant son départ et après son but.
        Vector2 Centre(float fait) { if (fait >= 0f && fait <= Longueur) return Point(fait); Vector2 bout = fait < 0f ? points[0] : points[points.Count - 1], sens = fait < 0f ? points[1] - points[0] : bout - points[points.Count - 2]; return bout + sens.normalized * (fait < 0f ? fait : fait - Longueur); }
        // Le travers de la route là, vers sa droite : celui de la corde d'un rayon à l'autre, qui tourne peu à peu dans un tournant.
        Vector2 Travers(float fait, float rayon) { Vector2 sens = Centre(fait + rayon) - Centre(fait - rayon); if (sens.sqrMagnitude < 1e-8f) sens = Centre(fait + rayon) - Centre(fait); sens.Normalize(); return new Vector2(sens.y, -sens.x); }
        // Un pan du ruban, de deux écarts au centre en `pa` à deux écarts en `pb`, chacun de ses coins posé sur le sol.
        void Pan(Vector2 pa, Vector2 na, Vector2 pb, Vector2 nb, float gaucheA, float droiteA, float gaucheB, float droiteB, Color32 couleur)
        {
            int i = sommets.Count; foreach (Vector2 p in new[] { pa + na * gaucheA, pb + nb * gaucheB, pb + nb * droiteB, pa + na * droiteA }) { sommets.Add(carte.SurLeSol(p.x, p.y, hauteur) - racine); normales.Add(Vector3.up); couleurs.Add(couleur); }
            triangles.Add(i); triangles.Add(i + 1); triangles.Add(i + 2); triangles.Add(i); triangles.Add(i + 2); triangles.Add(i + 3);
        }
    }
}
