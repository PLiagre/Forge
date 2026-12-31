using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Les arbres de la cité. Où pousse un bois, le site le dit case par case ; ici on choisit les pieds, les essences et les
    // tailles, toujours les mêmes pour un même site. Au-delà du site, les bois du lointain se prolongent en arbres.
    public sealed partial class CiteDeMontagne
    {
        const float AU_LOIN = 2700; // jusqu'où, depuis la place, les bois du lointain sont faits d'arbres
        readonly List<float2> arbresDesCours = new List<float2>(); // ceux que les objets évitent
        ReliefDuSite.Sol releve;

        // Personne n'y passe, rien n'y est semé, l'eau n'y coule pas et la roche ne le recouvre pas.
        bool Sauvage(float2 p, float marge = 0)
        {
            const int N = ReliefDuSite.COTE; float t = releve.largeur / N;
            for (int k = marge > 0 ? 4 : 0; k >= 0; k--)
            {
                float2 q = p + (k == 0 ? default : k == 1 ? new float2(marge, 0) : k == 2 ? new float2(-marge, 0) : k == 3 ? new float2(0, marge) : new float2(0, -marge));
                int i = (int)((q.x - releve.coin.x) / t), j = (int)((q.y - releve.coin.y) / t); if (i < 0 || j < 0 || i >= N || j >= N) return false;
                var m = releve.masques[j * N + i]; if (m.x > 0.1f || m.w > 0.08f || releve.roches[j * N + i].Efface > 0.4f) return false;
            }
            return EloignementDeLEau(p) > Site.LargeurDeLEau / 2 + 1.5f;
        }

        float EloignementDeLEau(float2 p)
        {
            float d = 1e9f;
            for (int i = 0; i + 1 < Site.Eau.Length; i++)
            {
                float2 a = new float2(Site.Eau[i].x, Site.Eau[i].y), e = new float2(Site.Eau[i + 1].x, Site.Eau[i + 1].y) - a;
                d = math.min(d, math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.lengthsq(e))));
            }
            return d;
        }

        float Couvert(float x, float z)
        {
            int n = Site.Couvert.Length; int i = (int)((x - Site.Coin.x) / Site.PasDuCouvert), j = (int)((z - Site.Coin.y) / Site.PasDuCouvert);
            return i < 0 || j < 0 || i >= n || j >= n ? 0 : (Site.Couvert[j][i] - '0') / 9f;
        }

        void Boiser(IEnumerable<LotDuSite> premiers)
        {
            var kit = ville.reglages.arbres; var plants = new List<Plant>(); var r = new Random(1400);
            int[] sapins = kit.Variantes("sapin"), melezes = kit.Variantes("meleze"), hetres = kit.Variantes("hetre"), frenes = kit.Variantes("frene"), fruitiers = kit.Variantes("fruitier"), buissons = kit.Variantes("buisson");
            int Un(int[] v) => v[r.NextInt(v.Length)];
            void Mettre(float2 p, float h, int essence, float taille) => plants.Add(new Plant { ou = new float3(p.x, h - 0.12f, p.y), taille = taille, lacet = r.NextFloat(0, 6.28f), hasard = r.NextFloat(), essence = essence });
            // En bas les feuillus, en haut les résineux, mêlés par taches.
            int DuBois(float2 p, float h)
            {
                float resineux = 0.33f + 0.6f * math.smoothstep(330, 820, h + 110 * noise.snoise(p * 0.004f)) + 0.3f * noise.snoise(p * 0.011f + 9);
                if (r.NextFloat() < resineux) return r.NextFloat() < 0.84f ? Un(sapins) : Un(melezes);
                return r.NextFloat() < 0.72f ? Un(hetres) : Un(frenes);
            }

            // Les bois du site : une case se partage en douze places ; plus elle est dense, plus il y en a de prises.
            float pas = Site.PasDuCouvert; int cote = Site.Couvert.Length;
            for (int j = 0; j < cote; j++)
                for (int i = 0; i < cote; i++)
                {
                    float dense = (Site.Couvert[j][i] - '0') / 9f; if (dense <= 0) continue;
                    for (int k = 0; k < 12; k++)
                    {
                        float2 p = new float2(Site.Coin.x, Site.Coin.y) + (new float2(i, j) + (new float2(k % 4, k / 4) + r.NextFloat2(0.08f, 0.92f)) / new float2(4, 3)) * pas;
                        if (r.NextFloat() > dense * 0.92f || !Sauvage(p, 1.2f)) continue;
                        float h = Sol(p), rive = EloignementDeLEau(p);
                        if (rive < 26) Mettre(p, h, r.NextFloat() < 0.5f ? Un(frenes) : Un(buissons), r.NextFloat(0.6f, 1.05f)); else Mettre(p, h, DuBois(p, h), r.NextFloat(0.72f, 1.2f));
                    }
                }
            // Des arbres seuls dans les prés, des haies au bord des champs.
            float bout = -Site.Coin.x - 40; int seuls = (int)math.round(2600 * math.square(bout / 960));
            for (int k = 0; k < seuls; k++)
            {
                float2 p = r.NextFloat2(-bout, bout); float tache = noise.snoise(p * 0.009f) + 0.6f * noise.snoise(p * 0.037f + 5);
                if (tache < 0.35f || Couvert(p.x, p.y) > 0.4f || !Sauvage(p, 2.5f) || math.distance(p, P(Cadrage.Milieu)) < Cadrage.Rayon) continue;
                Mettre(p, Sol(p), tache > 0.8f ? r.NextFloat() < 0.5f ? Un(hetres) : Un(frenes) : Un(buissons), r.NextFloat(0.65f, 1.1f));
            }
            foreach (var c in Site.Champs.Where(c => c.Contour.Min(q => q.magnitude) >= Cadrage.SansHaie))
                for (int i = 0; i < c.Contour.Length; i++)
                {
                    float2 a = P(c.Contour[i]), b = P(c.Contour[(i + 1) % c.Contour.Length]), n = math.normalize(new float2(b.y - a.y, a.x - b.x)); if (noise.snoise((a + b) * 0.01f) < -0.15f) continue;
                    for (float s = 2; s < math.distance(a, b); s += r.NextFloat(1.6f, 4.5f))
                    {
                        float2 p = math.lerp(a, b, s / math.distance(a, b)) + n * r.NextFloat(1.2f, 2.8f); if (noise.snoise(p * 0.05f) < -0.35f || !Sauvage(p, 0.6f)) continue;
                        Mettre(p, Sol(p), r.NextFloat() < 0.88f ? Un(buissons) : Un(frenes), r.NextFloat(0.55f, 0.95f));
                    }
                }
            // Un fruitier ou deux dans les cours assez grandes ; il leur faut des années : une maison bâtie depuis n'en a pas.
            foreach (var l in premiers)
            {
                float reste = l.Fond - l.Profondeur; if (reste < 6) continue;
                for (int k = r.NextInt(0, 3); k > 0; k--)
                {
                    Vector2 q = l.A + l.Vers * r.NextFloat(1.6f, l.Largeur - 1.6f) + l.VersLeFond * r.NextFloat(l.Profondeur + 4, l.Fond - 1.6f);
                    Mettre(P(q), Sol(q.x, q.y), r.NextFloat() < 0.8f ? Un(fruitiers) : Un(buissons), r.NextFloat(0.6f, 1.0f)); arbresDesCours.Add(P(q));
                }
            }
            // Les bois d'alentour, là où le lointain en porte.
            float bord = releve.largeur / 2; const float ECART = 9.5f;
            for (float z = -AU_LOIN; z < AU_LOIN; z += ECART)
                for (float x = -AU_LOIN; x < AU_LOIN; x += ECART)
                {
                    float2 p = new float2(x, z) + r.NextFloat2(0, ECART); if (math.cmax(math.abs(p)) < bord + 1 || r.NextFloat() > lointain.Bois(p.x, p.y) * 0.95f - 0.12f) continue;
                    float h = lointain.Sol(p.x, p.y); Mettre(p, h - 0.6f, DuBois(p, h), r.NextFloat(0.85f, 1.35f));
                }
            Percher(plants, sapins, buissons); Jardiner(plants);
            ville.Foret.Planter(plants);
        }

        // Les arbres des scènes et des friches, et ceux qui bordent les chemins, l'eau et les recoins. Ce qui avait poussé là où une scène
        // s'est ouverte n'y est plus. Une maison bâtie depuis a fait abattre ceux de sa parcelle qui la gênaient. Leurs tirages sont à eux.
        void Jardiner(List<Plant> plants)
        {
            var kit = ville.reglages.arbres; var r = new Random(Graine(5, 70)); var especes = new Dictionary<string, int[]>(); var toutes = scenes.Scenes.Concat(scenes.Friches.OrderBy(f => f.Key).SelectMany(f => f.Value)).ToList(); var cadres = toutes.Select(s => (s, de: math.min(math.min(s.Ici(0, 0), s.Ici(s.largeur, 0)), math.min(s.Ici(0, s.fond), s.Ici(s.largeur, s.fond))) - 1, a: math.max(math.max(s.Ici(0, 0), s.Ici(s.largeur, 0)), math.max(s.Ici(0, s.fond), s.Ici(s.largeur, s.fond))) + 1)).ToArray();
            bool Defriche(float2 p) { foreach (var (s, de, a) in cadres) if (math.all(p > de) && math.all(p < a)) { float2 q = p - s.coin; float x = math.dot(q, s.sens), z = math.dot(q, s.VersLeFond); if (x > -1 && x < s.largeur + 1 && z > -1 && z < s.fond + 1) return true; } return false; }
            plants.RemoveAll(p => Defriche(p.ou.xz));
            foreach (var a in toutes.SelectMany(s => s.arbres).Concat(scenes.Arbres))
            {
                if (!especes.TryGetValue(a.espece, out var v)) especes[a.espece] = v = kit.Variantes(a.espece);
                plants.Add(new Plant { ou = new float3(a.ou.x, Sol(a.ou) - 0.12f, a.ou.y), taille = a.taille, lacet = r.NextFloat(0, 6.28f), hasard = r.NextFloat(), essence = v[r.NextInt(v.Length)] }); arbresDesCours.Add(a.ou);
            }
        }

        // Ce qui s'accroche aux replats des falaises : des sapins rabougris là où la roche garde un peu de terre, des buissons sur les
        // rebords ; par touffes, et jamais au-dessus d'un vide que la roche ne porte pas. Leurs tirages sont à eux.
        void Percher(List<Plant> plants, int[] sapins, int[] buissons)
        {
            var r = new Random(Graine(3, 70)); var pris = new Dictionary<int2, List<float2>>();
            foreach (var v in falaises.Vires)
            {
                float touffe = noise.snoise(v.xz * 0.045f) + 0.5f * noise.snoise(v.xz * 0.16f + 7), tirage = r.NextFloat(), lacet = r.NextFloat(0, 6.28f), hasard = r.NextFloat(), t = r.NextFloat();
                if (v.w < 0.4f || tirage > 0.05f + 0.22f * math.saturate(touffe)) continue;
                bool sapin = t < 0.2f + 0.35f * math.saturate(touffe); float loin = sapin ? 2.6f : 1.3f; var c = (int2)math.floor(v.xz / 3); bool libre = true;
                for (int j = -1; j <= 1 && libre; j++) for (int i = -1; i <= 1 && libre; i++) if (pris.TryGetValue(c + new int2(i, j), out var la)) foreach (var q in la) libre &= math.distance(q, v.xz) > loin;
                if (!libre) continue; if (!pris.TryGetValue(c, out var ici)) pris[c] = ici = new List<float2>(); ici.Add(v.xz); int[] parmi = sapin ? sapins : buissons;
                plants.Add(new Plant { ou = new float3(v.x, v.y - (sapin ? 0.25f : 0.2f), v.z), taille = sapin ? math.lerp(0.16f, 0.46f, hasard * hasard) : math.lerp(0.28f, 0.62f, hasard), lacet = lacet, hasard = hasard, essence = parmi[(int)(t * 997) % parmi.Length] });
            }
        }

        // ---------- Les vues d'essai ----------

        // Les vues qui jugent la cité, en hiver et en automne, à l'heure où ses rues sont pleines. Une ville en armes n'en a pas : l'assaut a les siennes.
        const float PLEINE_HEURE = 11;
        public IReadOnlyList<VueDEssai> Vues()
        {
            if (EnArmes || !Batie || Rues != null && !Rues.Prete && Rues.Absence == null) return null; // la ville, et ses gens
            Vector3 S(float x, float haut, float z) => new Vector3(x, Sol(x, z) + haut, z); var vues = new List<VueDEssai>(); if (Rues != null && Rues.Peuple != null) Rues.Heure = PLEINE_HEURE;
            foreach (var (nom, s) in new[] { ("hiver", Saison.Hiver), ("automne", Saison.Automne) })
            {
                vues.Add(new VueDEssai("vallee-" + nom, s, S(360, 62, 560), S(-60, 0, 0), 48));
                vues.Add(new VueDEssai("bourg-" + nom, s, S(210, 58, -250), S(40, 0, 40), 48));
                vues.Add(new VueDEssai("forteresse-" + nom, s, S(-36, 22, -210), S(-240, 6, -140), 50));
                vues.Add(new VueDEssai("rue-" + nom, s, S(132, 1.7f, 9), S(60, 5, 6), 58));
                vues.Add(new VueDEssai("place-" + nom, s, S(-44, 1.7f, -8), S(20, 4, 8), 60));
                vues.Add(new VueDEssai("marche-" + nom, s, S(-50, 34, -34), S(10, 0, 8), 60));
            }
            if (Rues != null && Rues.Peuple != null) vues.AddRange(Passage(PeupleDeLaCite.A(PLEINE_HEURE) + (vues.Count + 1) * MesureDeMontagne.VUE));
            // La traversée : le bourg à hauteur de toit, cinquante mètres par seconde. Les maillages fins se font et se défont au passage.
            vues.Add(new VueDEssai("traversee", Saison.Hiver, S(-120, 26, 10), S(320, 6, -10), 55) { trajet = new Vector3(330, 0, -8) });
            // Et la ville telle que le monde la bâtit pendant qu'on la regarde.
            vues.Add(new VueDEssai("chantiers", Saison.Automne, S(210, 62, 20), S(-60, 0, -110), 48) { vivante = true });
            return vues;
        }
        // Une charrette qui vient vers nous, du bord de sa rue, dans deux vues qui se suivent : de l'une à l'autre elle a roulé. `quand` :
        // l'instant du jour où finit la première. Aucune si nulle charrette ne roule alors dans un endroit dégagé.
        IEnumerable<VueDEssai> Passage(float quand)
        {
            const float DEVANT = 6; foreach (var c in Rues.Peuple.Charrettes)
            {
                int k = 0; var a = c.Voir(quand, ref k); var b = c.Voir(quand + MesureDeMontagne.VUE, ref k); if (a.roule == null || b.roule != a.roule) continue; float t = quand + MesureDeMontagne.VUE + DEVANT - c.journee[k].debut; if (t > b.roule.Duree) continue;
                float2 oeil = b.roule.Ou(t, out var sens), cote = Attelage.Gauche(sens) * 1.9f; if (Rues.Lieux.Voies.Libre(oeil + cote)) oeil += cote; else if (Rues.Lieux.Voies.Libre(oeil - cote)) oeil -= cote; else continue; float2 vers = (a.ou.xz + b.ou.xz) / 2; float Pied(float2 p) => Rues.Lieux.Altitude(p);
                for (int n = 1; n <= 2; n++) yield return new VueDEssai("charrette-" + n, Saison.Automne, new Vector3(oeil.x, Pied(oeil) + 1.7f, oeil.y), new Vector3(vers.x, Pied(vers) + 1, vers.y), 55); yield break;
            }
        }
    }
}
