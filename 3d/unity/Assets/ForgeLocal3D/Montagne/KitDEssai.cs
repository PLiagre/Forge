using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // La planche du kit : sur trois terrasses en pente, les mêmes cinq parcelles bâties pauvres, puis aisées, puis riches ; à
    // côté, les bâtiments communs et les clôtures ; derrière, sur deux buttes, la forteresse à ses débuts et la citadelle. Son
    // plan est à elle : aucune donnée du monde ici. `-forgeKit` y ouvre le jeu construit.
    [RequireComponent(typeof(VilleDeMontagne))]
    public sealed class KitDEssai : MonoBehaviour, IVuesDEssai
    {
        public const string ARGUMENT = "-forgeKit", SCENE = "Forge_Montagne_Kit";
        const float COTE = 640, RANG = 27, MARCHE = 2.6f; static readonly Vector2 COIN = new Vector2(-COTE / 2, -COTE / 2 + 80);
        const int GRILLE = 1024, MASQUES = 2048;
        static readonly float2 BUTTE = new float2(-46, 150), CITADELLE = new float2(58, 172);

        VilleDeMontagne ville; bool bati; float saison = 1, versSaison = 1;

        // Trois terrasses, la rue de chacune en pente de 7 % ; deux buttes rocheuses derrière.
        static float Terrasse(float z) => z < 14 ? 0 : z < 14 + RANG ? 1 : 2;
        public static float Terrain(float x, float z)
        {
            float t = math.clamp((z - 13.2f) / 1.0f, 0, 1) + math.clamp((z - 13.2f - RANG) / 1.0f, 0, 1), dans = math.smoothstep(52, 40, math.abs(x)) * math.smoothstep(-26, -14, z);
            float y = -0.07f * math.clamp(x, -60, 60) + MARCHE * (dans * t + (1 - dans) * 2 * math.smoothstep(-20, 60, z));
            float Butte(float2 c, float r, float haut) { float d = math.distance(new float2(x, z), c) + 2.5f * noise.snoise(new float2(x, z) * 0.045f); return haut * math.smoothstep(r + 20, r, d); }
            float loin = math.max(math.abs(x) - 90, math.max(z - 215, -z - 50));
            return y + Butte(BUTTE, 17, 13) + Butte(CITADELLE, 40, 24) + 38 * math.smoothstep(0, 170, loin) + 0.5f * noise.snoise(new float2(x, z) * 0.02f) * math.smoothstep(60, 90, math.abs(x) + math.max(0, z - 60) * 0.5f);
        }

        void Start()
        {
            ville = GetComponent<VilleDeMontagne>(); ville.Preparer();
            Poser3Niveaux(); Communs(); Forteresses(); PeindreLeSol(); Boiser();
            ville.RefaireLeCiel(new Vector2(-128, -40), 256, 1024);
            ville.Ambiance.AltitudeDuSol = 0; ville.Ambiance.Appliquer(Saison.Hiver); bati = true;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void AuLancement()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), ARGUMENT) >= 0 && SceneManager.GetActiveScene().name != SCENE) SceneManager.LoadScene(SCENE);
        }

        void Update()
        {
            var k = Keyboard.current; if (k == null || !bati) return;
            if (k.tKey.wasPressedThisFrame) versSaison = 1 - versSaison;
            if (k.escapeKey.wasPressedThisFrame && !Application.isEditor) Application.Quit();
            if (Mathf.Approximately(saison, versSaison)) return;
            saison = Mathf.MoveTowards(saison, versSaison, Time.unscaledDeltaTime / 6);
            ville.Ambiance.Appliquer(Saison.Meler(Saison.Automne, Saison.Hiver, Mathf.SmoothStep(0, 1, saison)));
        }

        // Les cinq parcelles : leurs cotes et leur graine ne changent pas d'un niveau à l'autre.
        static readonly (uint graine, float largeur, float profondeur, int etages, UsageDeMaison usage, bool pignon)[] PARCELLES =
        {
            (211, 7.5f, 9.4f, 1, UsageDeMaison.Logis, true), (223, 9.0f, 9.0f, 1, UsageDeMaison.Echoppe, false), (227, 6.0f, 9.8f, 2, UsageDeMaison.Echoppe, true),
            (229, 9.2f, 8.8f, 1, UsageDeMaison.Etable, false), (233, 7.4f, 9.2f, 2, UsageDeMaison.Logis, true),
        };

        void Poser3Niveaux()
        {
            for (int rang = 0; rang < 3; rang++)
            {
                float z = rang * RANG, x = -24; var seuils = new float[PARCELLES.Length]; var xs = new float[PARCELLES.Length + 1]; xs[0] = x;
                for (int i = 0; i < PARCELLES.Length; i++) { xs[i + 1] = xs[i] + PARCELLES[i].largeur; seuils[i] = math.max(Terrain(xs[i], z), Terrain(xs[i + 1], z)) + 0.16f; }
                for (int i = 0; i < PARCELLES.Length; i++)
                {
                    var p = PARCELLES[i]; float b = z + p.profondeur; int etages = math.max(0, p.etages - (rang == 0 ? 1 : 0));
                    var f = new FicheDeMaison { graine = p.graine, niveau = rang + 1, largeur = p.largeur, profondeur = p.profondeur, etages = etages, usage = p.usage, pignonSurRue = p.pignon };
                    f.sol = new float4(Terrain(xs[i], z), Terrain(xs[i + 1], z), Terrain(xs[i], b), Terrain(xs[i + 1], b)) - seuils[i];
                    // Les trois premières se touchent, les deux autres sont seules : on voit leurs pignons.
                    if (i == 1 || i == 2) f.voisinGauche = CompositionDeMaison.HauteurDuMur(math.max(0, PARCELLES[i - 1].etages - (rang == 0 ? 1 : 0))) + seuils[i - 1] - seuils[i];
                    if (i == 0 || i == 1) f.voisinDroit = CompositionDeMaison.HauteurDuMur(math.max(0, PARCELLES[i + 1].etages - (rang == 0 ? 1 : 0))) + seuils[i + 1] - seuils[i];
                    float decale = i == 3 ? 2.4f : i == 4 ? 5.2f : 0;
                    ville.Elever(f, new Vector3(xs[i] + decale, seuils[i] - 0.07f * decale, z), 0, "Niveau " + (rang + 1) + " parcelle " + i);
                }
            }
            // Les murs qui tiennent les deux terrasses hautes, et les marches qui les relient.
            for (int rang = 1; rang < 3; rang++)
            {
                float z = 13.6f + (rang - 1) * RANG;
                foreach (var (x0, travees) in new[] { (-39f, 24), (0f, 26) })
                    ville.Elever(Ouvrages.Soutenement(ville.Kit, travees, (uint)(rang * 10 + travees), k => Terrain(x0 + k * 1.5f + 0.75f, z + 2) - Terrain(x0, z + 2)), new float4(-3, -3, 0, 0), new Vector3(x0, Terrain(x0, z + 2), z), 0, "Soutènement");
                for (int k = 0; k < 2; k++) ville.Disposer("escalier_de_rue", new Vector3(-1.5f, Terrain(-1.5f, z - 3) + k * 1.3f, z - 5.4f + k * 2.7f), 0, 3);
            }
        }

        void Communs()
        {
            Vector3 Sur(float x, float z) => new Vector3(x, Terrain(x, z), z);
            float4 Sol(MaisonComposee m, Vector3 ou, float lacet)
            {
                var q = Quaternion.Euler(0, lacet, 0); float4 s = 0; var e = m.emprise; var coins = new[] { new float2(e.x, e.y), new float2(e.z, e.y), new float2(e.x, e.w), new float2(e.z, e.w) };
                for (int i = 0; i < 4; i++) { Vector3 p = ou + q * new Vector3(coins[i].x, 0, coins[i].y); s[i] = Terrain(p.x, p.z) - ou.y; }
                return s;
            }
            void Elever(MaisonComposee m, Vector3 ou, float lacet, string nom) => ville.Elever(m, Sol(m, ou, lacet), ou, lacet, nom);
            Elever(Ouvrages.Grenier(ville.Kit, 5), Sur(33, 2), 0, "Grenier"); Elever(Ouvrages.Four(ville.Kit, 6), Sur(41, 3), -12, "Four");
            Elever(Ouvrages.Halle(ville.Kit, 7, 4), Sur(31, 28) + Vector3.up * 0.25f, 0, "Halle");
            Elever(Ouvrages.Chapelle(ville.Kit, 8, 4, true), Sur(32, 56) + Vector3.up * 0.3f, 0, "Église");
            ville.Disposer("fontaine", Sur(27, -6), 8, 2); ville.Disposer("croix", Sur(47, -4), 0, 1); ville.Disposer("puits", Sur(-30, -5), 20, 3); ville.Disposer("charrette", Sur(20, -7), 65, 2);
            foreach (var (sorte, x0, z0, n, porte) in new[] { ("pieux", -38f, -9f, 10, 6), ("osier", -22f, -9f, 10, -1), ("perches", -6f, -9f, 12, -1) })
                Elever(Ouvrages.Cloture(ville.Kit, sorte, n, (uint)(x0 + 90), porte, k => Terrain(x0 + k * 1.5f + 0.75f, z0) - Terrain(x0, z0)), Sur(x0, z0), 0, "Clôture " + sorte);
        }

        // Une enceinte fermée autour de `centre` : des tours rondes aux sommets, des courtines entre elles, la porte à la place d'un
        // pan. Rend les points de ses tours.
        void Enceindre(float2 centre, float rayon, int cotes, int porte, uint graine, bool toits, int etages)
        {
            var pts = new float2[cotes];
            for (int i = 0; i < cotes; i++) { float a = (i + 0.5f) * 2 * math.PI / cotes; pts[i] = centre + new float2(math.sin(a), -math.cos(a)) * rayon * (1 + 0.08f * math.sin(i * 2.1f)); }
            for (int i = 0; i < cotes; i++)
            {
                float2 a = pts[i], b = pts[(i + 1) % cotes], d = math.normalize(b - a); float lacet = math.degrees(math.atan2(-d.y, d.x)), long_ = math.distance(a, b);
                var o = new Vector3(a.x, Terrain(a.x, a.y), a.y);
                ville.Elever(Ouvrages.TourRonde(ville.Kit, graine + (uint)i, etages, false, toits || i % 2 == 0), new float4(-1, -1, -1, -1), o, lacet, "Tour " + i);
                float debut = Ouvrages.RAYON_DE_TOUR * 0.6f, fin = long_ - debut;
                if (i == porte)
                {
                    float2 m = (a + b) / 2 - d * 3.75f; float y = Terrain(m.x + d.x * 3.75f, m.y + d.y * 3.75f) + 0.1f;
                    ville.Elever(Ouvrages.Porte(ville.Kit, graine + 50, 4, toits, true), new float4(-1, -1, 0, 0), new Vector3(m.x, y, m.y), lacet, "Porte");
                    float demi = toits ? 5.2f : 3.6f;
                    Courir(a, d, debut, long_ / 2 - demi, graine + 60, false); Courir(a, d, long_ / 2 + demi, fin, graine + 61, false);
                }
                else Courir(a, d, debut, fin, graine + 70 + (uint)i, i % 3 == 0 && toits);
            }
        }
        void Courir(float2 a, float2 d, float debut, float fin, uint graine, bool hourdee)
        {
            int n = (int)math.ceil((fin - debut) / Ouvrages.COURTINE); if (n < 1) return;
            float pas = (fin - debut) / n; float2 o = a + d * debut; float Haut(int k) { float2 p = o + d * (pas * (k + 0.5f)); return math.round((Terrain(p.x, p.y)) * 2) / 2; }
            float y0 = Haut(0); var m = Ouvrages.Courtine(ville.Kit, n, graine, k => Haut(k) - y0, hourdee);
            var b = ville.Elever(m, new float4(-1, -1, 0, 0), new Vector3(o.x, y0, o.y), math.degrees(math.atan2(-d.y, d.x)), "Courtine");
            b.objet.transform.localScale = new Vector3(pas / Ouvrages.COURTINE, 1, 1);
        }

        void Forteresses()
        {
            Vector3 Sur(float2 p) => new Vector3(p.x, Terrain(p.x, p.y), p.y);
            void Elever(MaisonComposee m, float2 p, float lacet, string nom) => ville.Elever(m, new float4(-0.5f), Sur(p) + Vector3.up * 0.2f, lacet, nom);
            // Au départ : une tour, un logis, un mur.
            Elever(Ouvrages.TourCarree(ville.Kit, 21, 5, 4, true, false), BUTTE + new float2(-12, 0), 8, "Tour maîtresse"); Elever(Ouvrages.Logis(ville.Kit, 22, 7, 2, false), BUTTE + new float2(-1, 2), 8, "Logis");
            Courir(BUTTE + new float2(-13, -9), math.normalize(new float2(1, 0.06f)), 0, 24, 23, false);
            // La citadelle : l'enceinte à tours, la porte flanquée, le donjon à guettes, le grand logis, la chapelle.
            Enceindre(CITADELLE, 34, 7, 6, 300, true, 4);
            Elever(Ouvrages.TourCarree(ville.Kit, 31, 7, 6, true, true), CITADELLE + new float2(-6, 6), 4, "Donjon"); Elever(Ouvrages.Logis(ville.Kit, 32, 10, 3, true), CITADELLE + new float2(-22, -10), 12, "Grand logis");
            Elever(Ouvrages.Chapelle(ville.Kit, 33, 3, true), CITADELLE + new float2(12, -8), 20, "Chapelle");
        }

        void PeindreLeSol()
        {
            var h = new float[GRILLE * GRILLE]; var m = new half4[MASQUES * MASQUES];
            for (int j = 0; j < GRILLE; j++) for (int i = 0; i < GRILLE; i++) h[j * GRILLE + i] = Terrain(COIN.x + (i + 0.5f) * COTE / GRILLE, COIN.y + (j + 0.5f) * COTE / GRILLE);
            for (int j = 0; j < MASQUES; j++)
                for (int i = 0; i < MASQUES; i++)
                {
                    float x = COIN.x + (i + 0.5f) * COTE / MASQUES, z = COIN.y + (j + 0.5f) * COTE / MASQUES, axe = 6;
                    if (math.abs(x) < 60 && z > -20 && z < 70) for (int rang = 0; rang < 3; rang++) axe = math.min(axe, math.abs(z - (rang * RANG - 4.2f)));
                    m[j * MASQUES + i] = new half4(math.half(0.95f * math.smoothstep(3.4f, 1.4f, axe) * math.smoothstep(58, 48, math.abs(x))), default, math.half(math.saturate(axe / 6)), default);
                }
            ville.Sol.Poser(COIN, COTE, h, GRILLE, m, MASQUES);
        }

        void Boiser()
        {
            var arbres = ville.reglages.arbres; var plants = new List<Plant>(); var r = new Random(77); int[] sapins = arbres.Variantes("sapin"), hetres = arbres.Variantes("hetre"), melezes = arbres.Variantes("meleze");
            for (int i = 0; i < 14000; i++)
            {
                var p = new float2(r.NextFloat(COIN.x + 4, COIN.x + COTE - 4), r.NextFloat(COIN.y + 4, COIN.y + COTE - 4));
                if (math.abs(p.x) < 66 && p.y > -42 && p.y < 82 || math.distance(p, BUTTE) < 40 || math.distance(p, CITADELLE) < 66) continue;
                if (r.NextFloat() > 0.5f * math.smoothstep(-0.35f, 0.4f, noise.snoise(p * 0.012f)) + 0.02f) continue;
                var v = r.NextFloat() < 0.6f ? sapins : r.NextFloat() < 0.6f ? hetres : melezes;
                plants.Add(new Plant { ou = new float3(p.x, Terrain(p.x, p.y) - 0.1f, p.y), taille = r.NextFloat(0.75f, 1.15f), lacet = r.NextFloat(0, 6.28f), hasard = r.NextFloat(), essence = v[r.NextInt(v.Length)] });
            }
            ville.Foret.Planter(plants);
        }

        public IReadOnlyList<VueDEssai> Vues()
        {
            if (!bati) return null;
            Vector3 P(float x, float haut, float z) => new Vector3(x, Terrain(x, z) + haut, z); var vues = new List<VueDEssai>();
            foreach (var (nom, s) in new[] { ("hiver", Saison.Hiver), ("automne", Saison.Automne) })
            {
                vues.Add(new VueDEssai("niveaux-" + nom, s, new Vector3(-8, 24, -44), new Vector3(0, 4, 26), 46));
                vues.Add(new VueDEssai("communs-" + nom, s, P(56, 9, -16), new Vector3(34, 4, 22), 50));
                vues.Add(new VueDEssai("debuts-" + nom, s, P(-74, 8, 104), new Vector3(BUTTE.x, 20, BUTTE.y), 48));
                vues.Add(new VueDEssai("citadelle-" + nom, s, P(8, 16, 100), new Vector3(CITADELLE.x, 34, CITADELLE.y), 50));
            }
            return vues;
        }
    }
}
