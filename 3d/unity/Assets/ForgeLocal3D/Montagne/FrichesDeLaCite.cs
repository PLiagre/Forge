using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Les parcelles que personne n'a bâties. Dans une ville close, un sol qui attend sa maison n'est pas une pelouse : on y bêche un
    // courtil, on y met une chèvre, on y sèche le drap, ou la ronce y vient. Ce qui s'y trouve s'en va quand une maison s'y lève, et se
    // retire pendant qu'on choisit où bâtir.
    public sealed partial class ScenesDeLaCite
    {
        public readonly Dictionary<int, List<Scene>> Friches = new Dictionary<int, List<Scene>>(); // par rang de lot

        const float RETRAIT = 0.5f, DEUX_BOUTS = 16.5f; // du bord de la parcelle ; au-delà de cette longueur, elle a un devant et un fond

        static readonly Dictionary<string, (string nom, float poids)[]> FRICHES = new Dictionary<string, (string, float)[]>(StringComparer.Ordinal)
        {
            ["nobles"] = new[] { ("closerie", 3f), ("arbres", 2.6f), ("pâtis", 1.2f), ("vignette", 1f) },
            ["marchands"] = new[] { ("courtil", 2f), ("arbres", 2f), ("closerie", 1.2f), ("bûcher", 1f), ("linges", 0.8f) },
            ["clercs"] = new[] { ("courtil", 2.4f), ("arbres", 2f), ("closerie", 2f), ("vignette", 1.6f), ("ronces", 0.5f) },
            ["artisans"] = new[] { ("courtil", 2.4f), ("rames", 1f), ("bûcher", 1.4f), ("arbres", 1f), ("linges", 1.1f), ("pâtis", 0.9f), ("ronces", 0.9f) },
            ["tanneurs"] = new[] { ("peaux", 2f), ("courtil", 1.6f), ("ronces", 1.4f), ("pâtis", 1.2f), ("bûcher", 1f) },
            ["petites gens"] = new[] { ("courtil", 2.6f), ("pâtis", 2f), ("ronces", 1.5f), ("linges", 1.3f), ("arbres", 0.6f) },
            ["paysans"] = new[] { ("arbres", 2.2f), ("pâtis", 2.4f), ("courtil", 2f), ("vignette", 1f), ("ronces", 0.9f), ("foins", 1f) },
        };

        static readonly Dictionary<string, Genre> USAGES = new[]
        {
            new Genre { nom = "courtil", min = new float2(4.5f, 6), labour = 0.75f, meubler = Courtil },
            new Genre { nom = "arbres", min = new float2(4.5f, 6), passage = 0.05f, meubler = Vergerlet },
            new Genre { nom = "pâtis", min = new float2(4.5f, 6), passage = 0.16f, meubler = Patis },
            new Genre { nom = "ronces", min = new float2(4.5f, 4.5f), passage = 0.09f, meubler = Ronces },
            new Genre { nom = "bûcher", min = new float2(6, 6), passage = 0.5f, meubler = Bucher },
            new Genre { nom = "rames", min = new float2(4.5f, 6), passage = 0.26f, meubler = Rames },
            new Genre { nom = "linges", min = new float2(4.5f, 4.5f), passage = 0.22f, meubler = Linges },
            new Genre { nom = "peaux", min = new float2(4.5f, 4.5f), passage = 0.6f, meubler = Peaux },
            new Genre { nom = "closerie", min = new float2(6, 7.5f), passage = 0.2f, meubler = Closerie },
            new Genre { nom = "vignette", min = new float2(4.5f, 6), labour = 0.5f, meubler = Vigne },
            new Genre { nom = "foins", min = new float2(6, 7.5f), passage = 0.36f, meubler = Foins },
        }.ToDictionary(k => k.nom);

        // Ce que les voisins ont fait d'une parcelle vide : une chose par bout, jamais deux fois la même. `bati` : qui la touche, du premier jour.
        void Enfricher(LotDuSite l, CiteDeMontagne.Voisinage bati, CiteDeMontagne.Voisinage toutes)
        {
            // Une maison la ferme de son pignon et de la clôture de sa cour ; une friche déjà close, de la sienne.
            bool Clos(LotDuSite maison, LotDuSite voisine) => maison != null ? maison.Fond > l.Fond - 3 : voisine != null && voisine.Fond > l.Fond - 3 && Friches.TryGetValue(voisine.Rang, out var la) && la.All(s => s.close);
            bool gauche = Clos(bati.Gauche(l), toutes.Gauche(l)), droite = Clos(bati.Droite(l), toutes.Droite(l));
            var r = new Random(Hacher(P(l.A), 120)); float2 u = P(l.Vers), v = P(l.VersLeFond); float w = math.floor((l.Largeur - 0.7f) / PAS + 0.01f) * PAS, d = math.floor((l.Fond - 2 * RETRAIT) / PAS + 0.01f) * PAS; if (w < 3 * PAS - 0.01f || d < 3 * PAS - 0.01f) return;
            var bouts = new List<float2> { new float2(0, d) }; if (d > DEUX_BOUTS) { float devant = math.round(d * r.NextFloat(0.4f, 0.6f) / PAS) * PAS; bouts[0] = new float2(0, devant); bouts.Add(new float2(devant + 1.1f, math.floor((d - devant - 1.1f) / PAS + 0.01f) * PAS)); }
            var ici = new List<Scene>(); string avant = null;
            foreach (var bout in bouts)
            {
                var possibles = FRICHES[l.Classe].Where(f => f.nom != avant && w >= USAGES[f.nom].min.x - 0.01f && bout.y >= USAGES[f.nom].min.y - 0.01f).ToList(); if (possibles.Count == 0) continue;
                float t = r.NextFloat(possibles.Sum(f => f.poids)); var choisi = possibles[possibles.Count - 1]; foreach (var f in possibles) { if (t < f.poids) { choisi = f; break; } t -= f.poids; } var k = USAGES[avant = choisi.nom];
                var s = new Scene { sorte = k.nom, classe = l.Classe, zone = l.Zone, lot = l.Rang, coin = P(l.A) + u * ((l.Largeur - w) / 2) + v * (RETRAIT + bout.x), sens = u, largeur = w, fond = bout.y, passage = k.passage, labour = k.labour, porte = w / 2, closAGauche = gauche, closADroite = droite }; s.graine = Hacher(s.coin, 121); k.meubler(new Atelier(s)); ici.Add(s);
            }
            if (ici.Count > 0) Friches[l.Rang] = ici;
        }
        public static IEnumerable<string> UsagesDe(string classe) => FRICHES[classe].Select(f => f.nom);

        // Une allée le long d'un côté, et des planches bêchées dans l'autre sens que celles d'un grand potager : du devant vers le fond.
        static void Courtil(Atelier a)
        {
            bool gauche = a.Chance(0.5f); int nx = (int)math.round(a.W / PAS); string haie = a.Haie(); a.Clore(haie, 1, gauche ? 0 : nx - 1); float bord = Atelier.Epaisseur(haie), large = a.W - bord * 2 - 1.45f - 0.6f; int n = (int)math.floor(large / 1.3f + 0.02f) + 1;
            float X(float x) => gauche ? a.W - x : x; // compté depuis le côté que l'allée ne prend pas
            if (a.D > 8.9f && a.Chance(0.75f)) a.Planter("fruitier", X(bord + 1.2f), a.D - bord - 1.2f, a.r.NextFloat(0.6f, 0.9f)); a.Mettre("tonneau_d_eau", X(a.W - bord - 0.5f), a.D * a.r.NextFloat(0.35f, 0.7f), 0, 0.42f, 90); if (a.Chance(0.28f)) a.Semer("epouvantail", 0.35f, bord, a.W - bord, a.D * 0.4f, a.D - bord, 0, 40);
            for (int c = 0; c < n; c++) { string legume = Legume(a); a.Colonne(k => { if (k % 3 == 2 && a.Chance(0.55f)) legume = Legume(a); return legume; }, X(bord + 0.6f + (n == 1 ? large / 2 : c * large / (n - 1))), bord + 0.35f, a.D - bord - 0.2f, gauche ? 90 : -90); }
        }

        static void Vergerlet(Atelier a)
        {
            if (a.Chance(0.6f)) a.Clore(a.Haie(), 1); int cols = a.W > 7 ? 2 : 1, rang = 0; float loin = math.min(0.9f, a.W / 2 - 1.7f);
            for (float z = 2.1f; z <= a.D - 1.6f; z += 4.1f, rang++) for (int c = 0; c < cols; c++) { float x = cols == 1 ? a.W / 2 + ((rang & 1) * 2 - 1) * loin : a.W * (c == 0 ? 0.26f : 0.74f), zz = z + c * 1.5f; if (zz <= a.D - 1.5f && a.Chance(0.92f)) a.Planter("fruitier", x + a.r.NextFloat(-0.25f, 0.25f), zz + a.r.NextFloat(-0.35f, 0.35f), a.r.NextFloat(0.62f, 1)); }
            if (a.Classe != "nobles") { float t = a.r.NextFloat(); for (int k = a.r.NextInt(1, 4); k > 0; k--) a.Semer(t < 0.35f ? "mouton_" + a.r.NextInt(3) : t < 0.6f ? "oie_" + a.r.NextInt(2) : "poule_" + a.r.NextInt(2), t < 0.35f ? 0.75f : 0.45f, 0.8f); }
            if (a.Chance(0.18f)) a.Ruches(a.W / 2, a.D - 1.4f); if (a.Chance(0.4f)) a.Semer("panier_0", 0.35f, 0.8f); if (a.Chance(0.25f)) a.Semer("echelle", 0.5f, 0.8f); if (a.Chance(0.3f)) a.Semer("banc", 0.7f, 0.8f);
        }

        static void Patis(Atelier a)
        {
            a.Clore(a.Classe == "nobles" ? "muret_" : a.Chance(0.6f) ? "cloture_perches_" : "cloture_osier_", 1); a.Planter(a.Chance(0.5f) ? "buisson" : "fruitier", a.Chance(0.5f) ? 1.2f : a.W - 1.2f, a.D - 1.3f, a.r.NextFloat(0.55f, 0.85f));
            bool grande = a.W > 5.9f && a.D > 7.4f && a.Chance(a.Classe == "paysans" ? 0.6f : 0.25f); a.Semer("auge", 0.85f, 0.6f, a.W - 0.6f, a.D * 0.45f, a.D - 0.6f, 0, 20); if (a.Chance(0.5f)) a.Semer("foin", 0.95f, 0.6f);
            if (grande || a.Classe == "nobles") for (int k = a.D > 12 ? 2 : 1; k > 0; k--) a.Semer(a.Classe == "nobles" ? "cheval_" + a.r.NextInt(2) : "vache_" + a.r.NextInt(3), 1.3f, 0.6f);
            else { float t = a.r.NextFloat(); for (int k = a.r.NextInt(2, 5); k > 0; k--) a.Semer(t < 0.45f ? "chevre_0" : t < 0.75f ? "mouton_" + a.r.NextInt(3) : "porc_" + a.r.NextInt(2), 0.75f, 0.6f); if (a.Chance(0.4f)) a.Volaille(3, 0.5f, a.W - 0.5f, 0.5f, a.D * 0.6f); }
        }

        // Ce que laisse une maison tombée depuis longtemps : un bout de mur bas, des pierres, et la ronce.
        static void Ronces(Atelier a)
        {
            if (a.Chance(0.45f)) { float x = a.r.NextFloat(1.4f, math.max(1.5f, a.W - 2.2f)), z = a.r.NextFloat(1.6f, math.max(1.7f, a.D - 2.6f)); for (int k = 0; k < 2; k++) { a.Module("muret_rompu_" + k, x + k * PAS, z, 0); a.Garder(x + k * PAS, z, 0.8f); } a.Module("muret_rompu_" + a.r.NextInt(2), x - PAS / 2, z + PAS / 2, 90); a.Garder(x - PAS / 2, z + PAS / 2, 0.8f); }
            if (a.Chance(0.6f)) a.Semer("tas_de_pierres", 0.8f, 0.4f); if (a.Chance(0.14f)) a.Semer("charrette_cassee", 1.7f, 0.4f);
            for (int k = (int)(a.W * a.D / 13); k > 0; k--) { float x = a.r.NextFloat(0.7f, a.W - 0.7f), z = a.r.NextFloat(0.7f, a.D - 0.7f), t = a.r.NextFloat(); if (a.Libre(x, z, 0.7f)) a.Planter(t < 0.84f ? "buisson" : t < 0.95f ? "frene" : "houx", x, z, t < 0.84f ? a.r.NextFloat(0.4f, 0.95f) : a.r.NextFloat(0.3f, 0.5f)); }
            float b = a.r.NextFloat(); if (b < 0.25f) a.Semer("chevre_0", 0.7f, 0.5f); else if (b < 0.45f) a.Semer("corbeaux", 0.7f, 0.5f); else if (b < 0.6f) a.Semer("chat", 0.3f, 0.5f);
        }

        static void Bucher(Atelier a)
        {
            a.Semer("pile_de_troncs", 1.6f, 0.3f, a.W - 0.3f, a.D * 0.4f, a.D - 0.2f, a.Chance(0.5f) ? 0 : 90, 7); a.Semer("pile_de_planches", 1.25f, 0.3f, a.W - 0.3f, 0.3f, a.D - 0.3f, a.Chance(0.5f) ? 0 : 90, 8); a.Semer("billot", 0.95f, 0.3f); a.Semer("buches_0", 0.95f, 0.3f); if (a.Chance(0.6f)) a.Semer("buches_1", 0.7f, 0.3f);
            if (a.Chance(0.45f)) a.Semer("tas_de_pierres", 0.8f, 0.3f); if (a.Chance(0.35f)) a.Semer("charrette", 1.75f, 0.3f); if (a.Chance(0.4f)) a.Semer("brouette", 0.8f, 0.3f); if (a.Chance(0.3f)) a.Semer("chien_0", 0.5f, 0.3f);
        }

        static void Rames(Atelier a)
        {
            int cols = a.W > 7.4f ? 2 : 1; for (float z = 1.6f; z <= a.D - 0.8f; z += 2.4f) for (int c = 0; c < cols; c++) if (a.Chance(0.85f)) a.Mettre("rame_a_drap_" + a.r.NextInt(3), a.W * (cols == 1 ? 0.5f : c == 0 ? 0.26f : 0.74f), z, a.Chance(0.5f) ? 0 : 180, 1.1f, 3);
            a.Semer("panier_1", 0.35f, 0.3f); if (a.Chance(0.5f)) a.Semer("cuve_de_teinture_" + a.r.NextInt(3), 0.85f, 0.3f); if (a.Chance(0.4f)) a.Semer("ballots", 0.85f, 0.3f);
        }

        static void Linges(Atelier a)
        {
            for (float z = 1.4f; z <= a.D - 0.8f; z += 2.5f) if (a.Chance(0.8f)) a.Mettre("linge", a.W / 2, z, a.Chance(0.5f) ? 0 : 180, 1.1f, 5);
            a.Semer("cuvier", 0.65f, 0.2f); a.Semer("panier_1", 0.35f, 0.2f); a.Semer("seau", 0.25f, 0.2f); if (a.Chance(0.5f)) a.Volaille(a.r.NextInt(2, 5), 0.2f, a.W - 0.2f, 0.2f, a.D - 0.2f); if (a.Chance(0.4f)) a.Planter("buisson", a.W - 0.9f, a.D - 0.9f, 0.6f);
        }

        static void Peaux(Atelier a)
        {
            int n = math.max(2, (int)(a.W / 2)); for (float z = 1.2f; z <= a.D - 0.8f; z += 2.3f) for (int k = 0; k < n; k++) if (a.Chance(0.72f)) a.Mettre("peau_tendue_" + a.r.NextInt(2), 1 + k * (a.W - 2) / (n - 1), z, a.Chance(0.5f) ? 0 : 180, 0.72f, 9);
            a.Semer("tonneau", 0.4f, 0.2f); a.Semer("chevalet_a_peaux", 0.8f, 0.2f); if (a.Chance(0.4f)) a.Semer("tas_d_ordures", 0.8f, 0.2f);
        }

        // Un petit jardin d'agrément : une allée au milieu, du buis à l'entrée, des carrés et des fleurs de part et d'autre, un banc au fond.
        static void Closerie(Atelier a)
        {
            string haie = a.Classe == "clercs" ? "haie_haute" : "haie_taillee"; float porte = a.Clore(haie, 1), bord = Atelier.Epaisseur(haie); for (float z = 0.6f; z < a.D - 2.4f; z += 0.9f) a.Garder(porte, z, 0.42f); a.Mettre("banc_de_pierre", porte, a.D - bord - 0.6f, 0, 0.75f);
            foreach (int cote in new[] { -1, 1 })
            {
                float x0 = cote < 0 ? bord + 0.1f : porte + 0.55f, x1 = cote < 0 ? porte - 0.55f : a.W - bord - 0.1f, large = x1 - x0, mx = (x0 + x1) / 2; a.Mettre(a.Chance(0.5f) ? "buis_cone" : "buis_boule", cote < 0 ? x1 - 0.1f : x0 + 0.1f, bord + 0.45f, 0, 0.36f);
                for (float z = bord + 2.1f; z <= a.D - bord - 1.2f; z += 2.6f)
                    if (large > 2.2f && a.Chance(0.6f)) { if (a.Libre(mx, z, 1.05f)) a.Mettre("carre_de_simples", mx, z, 90 * a.r.NextInt(4), 1.15f); }
                    else a.Colonne(_ => a.Chance(0.6f) ? "planche_fleurs" : "planche_herbes", mx, z - 1.3f, z + 1.3f);
            }
            if (a.Chance(0.6f)) a.Semer("rosiers", 0.5f, bord); if (a.Chance(0.4f)) a.Planter("fruitier", a.Chance(0.5f) ? bord + 0.8f : a.W - bord - 0.8f, a.D - bord - 0.9f, 0.6f); if (a.Chance(0.3f)) a.Semer("pigeons", 0.6f, bord);
        }

        static void Foins(Atelier a)
        {
            a.Mettre("meule", a.W * a.r.NextFloat(0.42f, 0.58f), a.D - 2.3f, 0, 1.8f, 180); a.Semer("foin", 0.95f, 0.3f); if (a.Chance(0.6f)) a.Semer("charrette_de_foin", 1.85f, 0.2f, a.W - 0.2f, 0.2f, a.D - 3.6f, 90, 12); else a.Semer("boeufs", 1.5f, 0.3f); a.Volaille(a.r.NextInt(0, 4), 0.3f, a.W - 0.3f, 0.3f, a.D - 0.3f);
        }
    }
}
