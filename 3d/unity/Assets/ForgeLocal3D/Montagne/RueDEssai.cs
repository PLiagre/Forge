using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // La rue étalon : quarante mètres, dix maisons mitoyennes, une place et son puits. Elle fixe les matières, la lumière et
    // l'échelle du reste de la ville, et se juge à hauteur d'homme. Son plan est à elle : aucune donnée du monde ici. `-forgeRue`
    // y ouvre le jeu construit ; T y fait passer l'hiver et l'automne, Échap quitte.
    [RequireComponent(typeof(VilleDeMontagne))]
    public sealed class RueDEssai : MonoBehaviour, IVuesDEssai
    {
        public const string ARGUMENT = "-forgeRue", SCENE = "Forge_Montagne_Rue";
        const string AIDE = "ZQSD ou les flèches : marcher   ·   clic droit tenu : regarder   ·   Maj : courir   ·   Page haut, Page bas : monter, descendre   ·   T : hiver, automne   ·   Échap : quitter";
        public const float DEBUT = -20, FIN = 20, DEMI_RUE = 2.9f;
        const float COTE = 640; static readonly Vector2 COIN = new Vector2(-COTE / 2, -COTE / 2 + 60);
        const int GRILLE = 640, MASQUES = 2048;

        VilleDeMontagne ville;
        readonly List<(float2 a, float2 b)> facades = new List<(float2, float2)>();

        // L'axe serpente un peu : on ne voit jamais toute la rue d'un coup.
        public static float Axe(float z) => 1.5f * math.sin(z * 0.082f + 0.5f) * math.smoothstep(34, 14, z);
        static float2 Tangente(float z) => math.normalize(new float2(Axe(z + 0.05f) - Axe(z - 0.05f), 0.1f));

        public static float Terrain(float x, float z)
        {
            float rue = 0.038f * z + 0.12f * math.sin(z * 0.11f + 1), loin = math.max(0, math.abs(x - Axe(z)) - 5);
            return rue + 0.018f * loin * (x > 0 ? 1.7f : -0.6f) + 0.35f * math.sin(x * 0.045f + 0.7f) * math.cos(z * 0.038f) * math.saturate(loin / 20)
                 + 34 * math.smoothstep(16, 190, loin) + 22 * math.smoothstep(75, 260, z) + 2.2f * math.sin(x * 0.021f + 1.3f) * math.sin(z * 0.017f + 0.4f) * math.saturate((loin - 20) / 60);
        }

        void Start()
        {
            ville = GetComponent<VilleDeMontagne>();
            ville.Preparer();
            Batir();
            ville.Ambiance.AltitudeDuSol = 0;
            ville.Ambiance.Appliquer(Saison.Hiver); bati = true;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void AuLancement()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), ARGUMENT) >= 0 && SceneManager.GetActiveScene().name != SCENE) SceneManager.LoadScene(SCENE);
        }

        bool bati; float saison = 1, versSaison = 1; // 1, l'hiver ; 0, l'automne

        void Update()
        {
            var k = Keyboard.current; if (k == null || !bati) return;
            if (k.tKey.wasPressedThisFrame) versSaison = 1 - versSaison;
            if (k.escapeKey.wasPressedThisFrame && !Application.isEditor) Application.Quit();
            if (Mathf.Approximately(saison, versSaison)) return;
            saison = Mathf.MoveTowards(saison, versSaison, Time.unscaledDeltaTime / 6);
            ville.Ambiance.Appliquer(Saison.Meler(Saison.Automne, Saison.Hiver, Mathf.SmoothStep(0, 1, saison)));
        }

        void OnGUI() { if (bati && Time.timeSinceLevelLoad < 14 && Array.IndexOf(Environment.GetCommandLineArgs(), MesureDeMontagne.ARGUMENT) < 0) GUI.Label(new Rect(24, Screen.height - 40, Screen.width - 48, 30), AIDE); }

        // Les vues qui jugent la rue : à hauteur d'homme dedans, sur la place, puis d'un toit.
        public IReadOnlyList<VueDEssai> Vues()
        {
            if (!bati) return null;
            Vector3 P(float x, float haut, float z) => new Vector3(x, ville.Sol.Hauteur(x, z) + haut, z);
            var vues = new List<VueDEssai>();
            foreach (var (nom, s) in new[] { ("hiver", Saison.Hiver), ("automne", Saison.Automne) })
            {
                vues.Add(new VueDEssai("rue-" + nom, s, P(0.2f, 1.68f, -19), P(0.3f, 2.7f, 6), 58));
                vues.Add(new VueDEssai("milieu-" + nom, s, P(1.9f, 1.68f, -4), P(0.4f, 2.6f, 24), 58));
                vues.Add(new VueDEssai("place-" + nom, s, P(6.5f, 1.68f, 24), P(-3, 2.2f, 44), 60));
                vues.Add(new VueDEssai("toits-" + nom, s, P(40, 30, -34), P(0, 2, 16), 48));
            }
            return vues;
        }

        public void Batir()
        {
            ville.Vider(); facades.Clear();
            // Le terrain et le ciel viennent après les façades : elles disent où l'on marche.
            var gauche = new[]
            {
                Fiche(11, 2, 7.4f, 10.2f, 2, UsageDeMaison.Echoppe, true), Fiche(23, 1, 6.2f, 8.4f, 0, UsageDeMaison.Logis, false), Fiche(37, 2, 8.9f, 9.0f, 1, UsageDeMaison.Echoppe, false),
                Fiche(41, 3, 6.3f, 11.4f, 2, UsageDeMaison.Logis, true), Fiche(59, 2, 7.6f, 9.6f, 2, UsageDeMaison.Logis, true),
            };
            var droite = new[]
            {
                Fiche(67, 3, 8.8f, 9.0f, 2, UsageDeMaison.Echoppe, false), Fiche(71, 2, 6.1f, 10.4f, 2, UsageDeMaison.Echoppe, true), Fiche(83, 2, 7.5f, 9.2f, 1, UsageDeMaison.Etable, true),
                Fiche(97, 1, 7.7f, 7.6f, 1, UsageDeMaison.Logis, false), Fiche(103, 2, 5.9f, 9.8f, 2, UsageDeMaison.Logis, true),
            };
            Aligner(gauche, DEBUT, 1, "Gauche");
            Aligner(droite, FIN - 2.5f, -1, "Droite");
            // Le fond de la place.
            Aligner(new[] { Fiche(109, 3, 9.0f, 9.0f, 2, UsageDeMaison.Echoppe, false), Fiche(127, 2, 7.4f, 9.4f, 2, UsageDeMaison.Echoppe, true), Fiche(131, 2, 8.6f, 8.6f, 1, UsageDeMaison.Logis, false) },
                new float2(-12.5f, 45.5f), new float2(1, 0.05f), "Place");
            PeindreLeSol();
            Meubler();
            Boiser();
            ville.RefaireLeCiel(new Vector2(-96, -86), 192, 1024);
        }

        static FicheDeMaison Fiche(uint graine, int niveau, float largeur, float profondeur, int etages, UsageDeMaison usage, bool pignon) =>
            new FicheDeMaison { graine = graine, niveau = niveau, largeur = largeur, profondeur = profondeur, etages = etages, usage = usage, pignonSurRue = pignon };

        // Une rangée le long de la rue ; `sens` 1 : le côté gauche en montant, −1 le droit en descendant.
        void Aligner(FicheDeMaison[] fiches, float z, int sens, string nom)
        {
            var coins = new List<float2> { Bord(z, sens) };
            foreach (var f in fiches)
            {
                float suivant = z + sens * f.largeur;
                for (int k = 0; k < 6; k++) suivant += sens * (f.largeur - math.distance(coins[coins.Count - 1], Bord(suivant, sens)));
                coins.Add(Bord(suivant, sens)); z = suivant;
            }
            Dresser(fiches, coins, nom);
        }
        static float2 Bord(float z, int sens)
        {
            float2 t = Tangente(z), n = new float2(-t.y, t.x); // vers la gauche en montant
            return new float2(Axe(z), z) + n * (sens * DEMI_RUE * (1 + 0.05f * math.sin(z * 0.3f)));
        }
        void Aligner(FicheDeMaison[] fiches, float2 depuis, float2 vers, string nom)
        {
            var coins = new List<float2> { depuis };
            foreach (var f in fiches) coins.Add(coins[coins.Count - 1] + math.normalize(vers) * f.largeur);
            Dresser(fiches, coins, nom);
        }

        void Dresser(FicheDeMaison[] fiches, List<float2> coins, string nom)
        {
            var seuils = new float[fiches.Length];
            for (int i = 0; i < fiches.Length; i++) seuils[i] = math.max(Terrain(coins[i].x, coins[i].y), Terrain(coins[i + 1].x, coins[i + 1].y)) + 0.16f;
            for (int i = 0; i < fiches.Length; i++)
            {
                var f = fiches[i]; float2 a = coins[i], b = coins[i + 1], x = math.normalize(b - a), fond = new float2(-x.y, x.x);
                float2 c = a + fond * f.profondeur, d = b + fond * f.profondeur;
                f.sol = new float4(Terrain(a.x, a.y), Terrain(b.x, b.y), Terrain(c.x, c.y), Terrain(d.x, d.y)) - seuils[i];
                if (i > 0) f.voisinGauche = CompositionDeMaison.HauteurDuMur(fiches[i - 1].etages) + seuils[i - 1] - seuils[i];
                if (i + 1 < fiches.Length) f.voisinDroit = CompositionDeMaison.HauteurDuMur(fiches[i + 1].etages) + seuils[i + 1] - seuils[i];
                ville.Elever(f, new Vector3(a.x, seuils[i], a.y), math.degrees(math.atan2(-x.y, x.x)), nom + " " + i);
                facades.Add((a, b));
            }
        }

        void PeindreLeSol()
        {
            var h = new float[GRILLE * GRILLE]; var m = new half4[MASQUES * MASQUES];
            for (int j = 0; j < GRILLE; j++)
                for (int i = 0; i < GRILLE; i++) h[j * GRILLE + i] = Terrain(COIN.x + (i + 0.5f) * COTE / GRILLE, COIN.y + (j + 0.5f) * COTE / GRILLE);
            for (int j = 0; j < MASQUES; j++)
                for (int i = 0; i < MASQUES; i++)
                {
                    var p = new float2(COIN.x + (i + 0.5f) * COTE / MASQUES, COIN.y + (j + 0.5f) * COTE / MASQUES);
                    // Loin de la rue, personne ne passe.
                    if (math.abs(p.x) > 24 || p.y < -90 || p.y > 60) { m[j * MASQUES + i] = new half4(default, default, math.half(1), default); continue; }
                    float axe = math.abs(p.x - Axe(p.y)) * Tangente(p.y).y, place = Place(p);
                    // On marche surtout au milieu ; un peu moins le long des murs, où la neige s'entasse.
                    float rue = p.y < FIN + 3 ? math.smoothstep(3.1f, 1.15f, axe) : 0;
                    float passage = math.max(rue * 0.95f, place);
                    float porte = 0;
                    foreach (var b in ville.Batiments)
                    {
                        Vector3 s = b.objet.transform.TransformPoint(b.maison.porte);
                        porte = math.max(porte, 0.8f * math.smoothstep(2.6f, 0.5f, math.distance(p, new float2(s.x, s.z))));
                    }
                    passage = math.max(passage, porte);
                    float pave = math.smoothstep(9.5f, 7.5f, math.distance(p, new float2(0.5f, 33))) * 0.95f;
                    m[j * MASQUES + i] = new half4(math.half(math.saturate(passage)), math.half(pave), math.half(math.saturate(p.y < FIN + 6 ? axe / 6 : 1)), default);
                }
            ville.Sol.Poser(COIN, COTE, h, GRILLE, m, MASQUES);
        }

        // La place : foulée autour du puits et sur les chemins qui la traversent.
        static float Place(float2 p)
        {
            float r = math.distance(p, new float2(0.5f, 33)), dans = math.smoothstep(15, 11, math.length((p - new float2(0.5f, 32)) * new float2(1, 1.05f)));
            float chemin(float2 a, float2 b) { float2 v = b - a; float t = math.saturate(math.dot(p - a, v) / math.dot(v, v)); return math.smoothstep(2.1f, 0.7f, math.distance(p, a + v * t)); }
            float c = math.max(math.max(chemin(new float2(Axe(20), 20), new float2(-6, 45)), chemin(new float2(Axe(20), 20), new float2(8, 45))), chemin(new float2(-14, 34), new float2(14, 31)));
            return dans * math.max(0.32f, math.max(0.9f * c, 0.85f * math.smoothstep(3.4f, 1.6f, r)));
        }

        // Le bois sur les pentes, des arbres isolés dans les prés, quelques fruitiers derrière les maisons.
        void Boiser()
        {
            var arbres = ville.reglages.arbres; var plants = new List<Plant>(); var r = new Random(1400);
            int[] sapins = arbres.Variantes("sapin"), melezes = arbres.Variantes("meleze"), hetres = arbres.Variantes("hetre"), frenes = arbres.Variantes("frene"), fruitiers = arbres.Variantes("fruitier"), buissons = arbres.Variantes("buisson");
            int Un(int[] v, ref Random q) => v[q.NextInt(v.Length)];
            for (int i = 0; i < 9000; i++)
            {
                var p = new float2(r.NextFloat(COIN.x + 4, COIN.x + COTE - 4), r.NextFloat(COIN.y + 4, COIN.y + COTE - 4));
                float loin = math.max(math.abs(p.x) - 22, math.max(p.y - 62, -p.y - 60)), tache = noise.snoise(p * 0.011f) + 0.5f * noise.snoise(p * 0.031f + 7), haut = Terrain(p.x, p.y);
                if (loin < 0) continue;
                float bois = math.saturate((haut - 5) / 9) * math.smoothstep(-0.5f, 0.25f, tache);
                float sort = r.NextFloat(); int essence; float taille = r.NextFloat(0.72f, 1.18f);
                if (sort < bois * 0.55f) essence = haut + 6 * noise.snoise(p * 0.02f + 31) > 16 ? r.NextFloat() < 0.8f ? Un(sapins, ref r) : Un(melezes, ref r) : r.NextFloat() < 0.62f ? Un(hetres, ref r) : r.NextFloat() < 0.5f ? Un(frenes, ref r) : Un(sapins, ref r);
                else if (sort < bois * 0.55f + 0.012f) essence = r.NextFloat() < 0.4f ? Un(hetres, ref r) : r.NextFloat() < 0.5f ? Un(frenes, ref r) : Un(sapins, ref r);
                else if (sort < bois * 0.55f + 0.035f && loin < 90) essence = r.NextFloat() < 0.3f ? Un(fruitiers, ref r) : Un(buissons, ref r);
                else continue;
                plants.Add(new Plant { ou = new float3(p.x, haut - 0.1f, p.y), taille = taille, lacet = r.NextFloat(0, 6.28f), hasard = r.NextFloat(), essence = essence });
            }
            ville.Foret.Planter(plants);
        }

        void Meubler()
        {
            Vector3 Sur(float x, float z) => new Vector3(x, Terrain(x, z), z);
            ville.Disposer("puits", Sur(0.5f, 33), 24, 3);
            ville.Disposer("charrette", Sur(-6.2f, 29.5f) + Vector3.up * 0.0f, 205, 5);
            var r = new Random(77);
            // Contre les façades : du bois près des portes, des tonneaux et des caisses près des échoppes.
            for (int i = 0; i < ville.Batiments.Count; i++)
            {
                var b = ville.Batiments[i]; var t = b.objet.transform; float l = math.distance(facades[i].a, facades[i].b);
                float porte = b.maison.porte.x; bool echoppe = !float.IsNaN(b.maison.enseigne.x);
                void Contre(string piece, float x, float z, float tour, uint g, float e = 1)
                {
                    Vector3 p = t.TransformPoint(new Vector3(x, 0, z)); p.y = Terrain(p.x, p.z);
                    ville.Disposer(piece, p, t.eulerAngles.y + tour, g, e);
                }
                float libre = porte < l / 2 ? l - 0.9f : 0.9f;
                if (echoppe)
                {
                    Contre("tonneau", porte + (porte < l / 2 ? -0.95f : 0.95f) * 0.95f, -0.42f, r.NextFloat(0, 90), r.NextUInt());
                    Contre("caisse_" + r.NextInt(0, 2), libre, -0.45f, r.NextFloat(-12, 12), r.NextUInt());
                    if (r.NextBool()) Contre("sac_" + r.NextInt(0, 2), libre + (porte < l / 2 ? -0.75f : 0.75f), -0.38f, r.NextFloat(0, 360), r.NextUInt());
                }
                else if (r.NextFloat() < 0.8f) Contre("buches_" + r.NextInt(0, 2), math.clamp(libre, 1.1f, l - 1.1f), -0.12f, 0, r.NextUInt());
                if (!echoppe && r.NextFloat() < 0.4f) Contre("banc", l / 2, -0.36f, 0, r.NextUInt());
            }
            ville.Disposer("tonneau", Sur(-5.1f, 28.1f), 10, 2); ville.Disposer("caisse_0", Sur(-4.2f, 27.7f), 22, 4); ville.Disposer("seau", Sur(1.7f, 32.1f), 0, 2);
            ville.Disposer("tonneau", Sur(7.8f, 38.5f), 40, 6); ville.Disposer("caisse_1", Sur(8.7f, 38.9f), 70, 1);
        }
    }
}
