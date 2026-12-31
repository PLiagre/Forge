using System;
using System.Collections;
using System.Collections.Generic;
using Forge.Montagne;
using Forge.Pont;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Bataille
{
    // Le champ de bataille dressé dans la ville de montagne : le sol, l'eau, les bois, les alentours et la saison du jour. Il emprunte à Chambéry sa
    // terre, ses arbres et sa lumière ; il n'a ni rue ni maison.
    public sealed class TerrainDeBataille : DecorDeBataille
    {
        const float ECART = 9.5f, AU_LOIN = 2700;   // entre deux arbres d'un bois d'alentour ; jusqu'où l'horizon est fait d'arbres
        const float SERRE = 5.1f;                   // entre deux arbres d'un bois du champ

        public ReliefDeBataille.Terre Terre { get; private set; }
        NativeArray<float> hauteurs; Texture2D alentours; ReglagesDeMontagne reglages; VilleDeMontagne ville; Lointain lointain;

        public override Relief Relief => new Relief { hauteurs = hauteurs, coin = Terre.coin, maille = ReliefDeBataille.LARGEUR / ReliefDeBataille.COTE, cote = ReliefDeBataille.COTE };
        public override float Hauteur(float x, float z) => Terre.Hauteur(new float2(x, z));

        // Le décor d'un jour, tel que le monde dit le sol : une neige qui tient s'il en compte, de la boue s'il en compte. La ville du même jour, elle, suit le calendrier : là où il met de la
        // neige, un champ boueux ou sec en garde des plaques, et l'on passe de l'une à l'autre sans changer d'hiver.
        public static Saison SaisonDuChamp(float jour, string sol)
        {
            var s = Saison.DuJour(jour);
            if (sol == "neige") { if (s.couverture < 0.7f) s = Saison.Meler(s, Saison.DuJour(20), 0.9f); s.pleine = 1; return Lever(s); }
            if (s.couverture > 0.03f)
            {
                // Le redoux, ou le gel sur un sol que le vent a balayé : l'herbe est grise, les arbres sont nus, la neige ne reste qu'à l'ombre et dans les creux.
                float force = s.force, reste = (sol == "boue" ? 0.34f : 0.24f) * math.saturate(s.couverture / Saison.Hiver.couverture); s = Saison.Meler(Saison.DuJour(326), Saison.DuJour(78), sol == "boue" ? 0.7f : 0.25f); s.couverture = reste; s.epaisseur = 0.08f * reste; s.fonte = sol == "boue" ? 0.95f : 0.5f; s.branches = 0; s.feuillage = 0.05f; s.feuilles = 0.35f; s.verdeur = 0.24f; s.givre = sol == "boue" ? 0 : 0.25f; s.force = math.max(s.force, force);
            }
            s.humidite = sol == "boue" ? math.max(0.88f, s.humidite) : math.min(0.24f, s.humidite); return Lever(s);
        }

        // On se bat quand la brume du matin est levée : d'un bout du champ on voit l'autre. Le pré est pâturé, l'herbe n'y monte pas aux genoux.
        static Saison Lever(Saison s) { s.nappe *= 0.12f; s.densite *= 0.62f; s.tonte = 1; return s; }

        public override IEnumerator Batir(VilleDeMontagne ville, BatailleLue b, int port)
        {
            Ville = this.ville = ville; Pret = false; Defaire(); var champ = b.Champ; uint graine = math.hash(new int3((int)b.CellId, (int)b.Rang, 77)) | 1;
            alentours = Alentours.Image(champ.Relief, (int)b.CellId, (int)b.Rang, ville.reglages.lointain); yield return null;
            Terre = ReliefDeBataille.Faire(champ, alentours, graine); hauteurs = new NativeArray<float>(Terre.hauteurs, Allocator.Persistent); yield return null;
            ville.Sol.Poser(Terre.coin, ReliefDeBataille.LARGEUR, Terre.hauteurs, ReliefDeBataille.COTE, Terre.masques, ReliefDeBataille.COTE, Terre.cultures, cheminsNets: true); yield return null;
            reglages = Instantiate(ville.reglages); reglages.lointain = alentours; lointain = Enfant("Alentours").AddComponent<Lointain>(); lointain.Preparer(reglages); lointain.Poser(ReliefDeBataille.DEMI, Hauteur, Couvert); yield return null;
            if (Terre.eau.Length > 0) Enfant("Ruisseau").AddComponent<Riviere>().Poser(ville.reglages, Terre.eau, champ.LargeurDeLEau); yield return null;
            Bourgade(graine); yield return null; var plants = new List<Plant>(60000); Boiser(plants, graine); yield return null; ville.Foret.Planter(plants); yield return null;
            ville.RefaireLeCiel(new Vector2(-32, -32), 64, 64); ville.Ambiance.AltitudeDuSol = Terre.altitude; Saison = SaisonDuChamp(b.Date.JourDeLAnnee, champ.Sol); ville.Ambiance.Appliquer(Saison); Pret = true;
        }

        void Defaire()
        {
            if (ville != null) ville.Vider();
            for (int k = transform.childCount - 1; k >= 0; k--) Destroy(transform.GetChild(k).gameObject); if (hauteurs.IsCreated) hauteurs.Dispose(); if (reglages != null) Destroy(reglages); if (alentours != null) Destroy(alentours);
        }
        void OnDestroy() => Defaire();

        // ---------- Le hameau ----------

        // Des fermes de part et d'autre du chemin, une chapelle un peu à l'écart, et leurs fumées. Personne ne s'y bat : le champ s'arrête avant.
        void Bourgade(uint graine)
        {
            if (Terre.hameau.z <= 0) return; var r = new Random(graine ^ 0x5bd1e995); var fil = Terre.chemin; float2 milieu = Terre.hameau.xy; int k0 = 0; for (int i = 1; i < fil.Length; i++) if (math.distance(fil[i], milieu) < math.distance(fil[k0], milieu)) k0 = i; var conduits = new List<Vector3>();
            void Dresser(MaisonComposee m, float2 coin, float2 facade, string nom)
            {
                float lacet = CiteDeMontagne.Lacet(facade); var q = Quaternion.Euler(0, lacet, 0); float4 e = m.emprise, sols = default; float2[] coins = { e.xy, e.zy, e.xw, e.zw }; for (int c = 0; c < 4; c++) { Vector3 p = q * new Vector3(coins[c].x, 0, coins[c].y); sols[c] = Hauteur(coin.x + p.x, coin.y + p.z); }
                float y = math.min(math.cmax(sols), math.csum(sols) / 4 + 0.4f) + 0.12f; var b = ville.Elever(m, sols - y, new Vector3(coin.x, y, coin.y), lacet, nom, true); foreach (var c in m.conduits) conduits.Add(b.objet.transform.TransformPoint(c));
            }
            int[] graines = { 11, 23, 37, 41, 59, 67, 71, 83, 97, 103, 109, 127 }; int rang = 0;
            foreach (int cote in new[] { 1, -1 })
                for (float l = -58 + r.NextFloat(0, 12); l < 58; l += r.NextFloat(17, 27))
                {
                    int k = math.clamp(k0 + (int)math.round(l / 6), 1, fil.Length - 2); float2 long_ = math.normalizesafe(fil[k + 1] - fil[k - 1]), dehors = new float2(-long_.y, long_.x) * cote; float w = r.NextFloat(6.5f, 9.5f), recul = r.NextFloat(5.5f, 10);
                    // La façade regarde le chemin : le fond de la maison est à gauche de sa façade.
                    float2 facade = -cote * long_; float a = r.NextFloat(-0.16f, 0.16f); facade = new float2(facade.x * math.cos(a) - facade.y * math.sin(a), facade.x * math.sin(a) + facade.y * math.cos(a)); float2 fond = new float2(-facade.y, facade.x); if (math.dot(fond, dehors) < 0) facade = -facade;
                    var fiche = new FicheDeMaison { graine = (uint)graines[rang % graines.Length] + (uint)(rang * 13), niveau = r.NextFloat() < 0.75f ? 1 : 2, largeur = w, profondeur = r.NextFloat(8, 11.5f), etages = r.NextFloat() < 0.7f ? 0 : 1, usage = r.NextFloat() < 0.36f ? UsageDeMaison.Etable : UsageDeMaison.Logis, pignonSurRue = r.NextBool() };
                    float2 coin = fil[k] + dehors * recul - facade * w / 2, profond = new float2(-facade.y, facade.x) * fiche.profondeur, autre = coin + facade * w; float seuil = math.max(Hauteur(coin.x, coin.y), Hauteur(autre.x, autre.y)) + 0.16f;
                    fiche.sol = new float4(Hauteur(coin.x, coin.y), Hauteur(autre.x, autre.y), Hauteur(coin.x + profond.x, coin.y + profond.y), Hauteur(autre.x + profond.x, autre.y + profond.y)) - seuil;
                    var ferme = ville.Elever(fiche, new Vector3(coin.x, seuil, coin.y), CiteDeMontagne.Lacet(facade), "Ferme " + rang++, true); foreach (var c in ferme.maison.conduits) conduits.Add(ferme.objet.transform.TransformPoint(c));
                }
            { int k = math.clamp(k0 + 3, 1, fil.Length - 2); float2 long_ = math.normalizesafe(fil[k + 1] - fil[k - 1]), dehors = new float2(-long_.y, long_.x); float2 facade = -long_; if (math.dot(new float2(-facade.y, facade.x), dehors) < 0) facade = -facade; Dresser(Ouvrages.Chapelle(ville.Kit, 7, 4, true), fil[k] + dehors * 33, facade, "Chapelle du hameau"); }
            Enfant("Fumées du hameau").AddComponent<Fumees>().Poser(ville.reglages, conduits, new List<Vector3>());
        }

        // ---------- Les arbres ----------

        float Dehors(float2 p) => math.cmax(math.abs(p) - new float2(Terre.champ.Largeur, Terre.champ.Profondeur) / 2); // de combien ce point est hors du champ

        // La part de bois en un point du terrain : dans le champ, ceux du monde ; au-delà, ce que la pente et l'altitude laissent, un peu à l'écart.
        float Couvert(float x, float z)
        {
            float2 p = new float2(x, z); float b = 0; foreach (var r in Terre.champ.Bois) if (math.distance(p, r.Centre) < r.Rayon + 34) b = math.max(b, math.smoothstep(6, -9, ReliefDeBataille.HorsDuBois(new float3(r.Centre, r.Rayon), p))); float dehors = Dehors(p); if (dehors < 10) return b;
            float h = Hauteur(x, z), pente = math.length(new float2(Hauteur(x + 25, z) - Hauteur(x - 25, z), Hauteur(x, z + 25) - Hauteur(x, z - 25))) / 50;
            float d = math.smoothstep(-0.2f, 0.5f, 0.6f * noise.snoise(p * 0.0021f) + 0.4f * noise.snoise(p * 0.0075f) + 2.2f * (pente - 0.16f) + 0.004f * (h - 330)) * math.smoothstep(1.15f, 0.8f, pente) * math.smoothstep(1650, 1450, h); return math.max(b, d * math.smoothstep(10, 90, dehors));
        }

        // La distance de ce point à la maison la plus proche, à peu près.
        float LoinDesMurs(float2 p) { float d = 1e9f; foreach (var b in ville.Batiments) { Vector3 q = b.objet.transform.InverseTransformPoint(new Vector3(p.x, b.objet.transform.position.y, p.y)); float4 e = b.maison.emprise; d = math.min(d, math.length(math.max(math.max(e.xy - new float2(q.x, q.z), new float2(q.x, q.z) - e.zw), 0))); } return d; }

        void Boiser(List<Plant> plants, uint graine)
        {
            var kit = ville.reglages.arbres; var r = new Random(graine); var champ = Terre.champ; bool montagne = Alentours.EnMontagne(champ.Relief), marais = champ.Relief == "marais";
            int[] sapins = kit.Variantes("sapin"), melezes = kit.Variantes("meleze"), hetres = kit.Variantes("hetre"), frenes = kit.Variantes("frene"), saules = kit.Variantes("saule"), tilleuls = kit.Variantes("tilleul"), fruitiers = kit.Variantes("fruitier"), buissons = kit.Variantes("buisson");
            int Un(int[] v) => v[r.NextInt(v.Length)];
            void Mettre(float2 p, float h, int essence, float taille) => plants.Add(new Plant { ou = new float3(p.x, h - 0.12f, p.y), taille = taille, lacet = r.NextFloat(0, 6.28f), hasard = r.NextFloat(), essence = essence });
            // En bas les feuillus, en haut les résineux, mêlés par taches ; un marais n'a que des arbres d'eau.
            int DuBois(float2 p, float h)
            {
                if (marais) return r.NextFloat() < 0.6f ? Un(saules) : Un(frenes); float resineux = (montagne ? 0.3f : 0.02f) + 0.6f * math.smoothstep(330, 820, h + 110 * noise.snoise(p * 0.004f)) + 0.3f * noise.snoise(p * 0.011f + 9);
                if (r.NextFloat() < resineux) return r.NextFloat() < 0.84f ? Un(sapins) : Un(melezes); float s = r.NextFloat(); return s < 0.66f ? Un(hetres) : s < 0.9f ? Un(frenes) : Un(tilleuls);
            }

            // Les bois du champ : serrés dedans, des buissons à l'orée.
            foreach (var bois in champ.Bois)
            {
                float2 c = bois.Centre; float rayon = bois.Rayon + 30; var rond = new float3(c, bois.Rayon);
                for (float y = -rayon; y < rayon; y += SERRE)
                    for (float x = -rayon; x < rayon; x += SERRE)
                    {
                        float2 p = c + new float2(x, y) + r.NextFloat2(0, SERRE); float d = ReliefDeBataille.HorsDuBois(rond, p); if (d > 16 || !Terre.Libre(p, 1.5f)) continue;
                        // Hors de la lisière, des buissons et de jeunes arbres, de plus en plus rares.
                        if (d > 3) { if (r.NextFloat() < 0.2f * (1 - d / 16)) Mettre(p, Hauteur(p.x, p.y), r.NextFloat() < 0.8f ? Un(buissons) : Un(frenes), r.NextFloat(0.35f, 0.8f)); } else if (d > -6) { if (r.NextFloat() < 0.55f) Mettre(p, Hauteur(p.x, p.y), r.NextFloat() < 0.75f ? Un(buissons) : Un(frenes), r.NextFloat(0.55f, 0.95f)); } else if (r.NextFloat() < 0.84f) { float h = Hauteur(p.x, p.y); Mettre(p, h, DuBois(p, h), r.NextFloat(0.72f, 1.15f)); }
                    }
            }

            // Autour du hameau, des vergers.
            if (Terre.hameau.z > 0) for (int k = 0; k < 46; k++) { float a = r.NextFloat(0, 6.28f), d = r.NextFloat(24, Terre.hameau.z + 26); float2 p = Terre.hameau.xy + d * new float2(math.cos(a), math.sin(a)); if (LoinDesMurs(p) > 4.5f && ReliefDeBataille.LoinDuFil(Terre.chemin, p) > 5) Mettre(p, Hauteur(p.x, p.y), r.NextFloat() < 0.7f ? Un(fruitiers) : r.NextFloat() < 0.5f ? Un(tilleuls) : Un(buissons), r.NextFloat(0.7f, 1.1f)); }

            // Au bord de l'eau, des saules et des buissons, par bouquets : entre deux, le ruisseau se voit.
            for (int i = 1; i + 1 < Terre.eau.Length; i++)
            {
                float2 a = new float2(Terre.eau[i].x, Terre.eau[i].y), s = math.normalizesafe(new float2(Terre.eau[i + 1].x, Terre.eau[i + 1].y) - a), n = new float2(-s.y, s.x); bool nu = noise.snoise(a * 0.02f + 60) < (Dehors(a) < 0 ? -0.05f : -0.45f);
                for (int cote = -1; cote <= 1; cote += 2) for (int k = 0; k < 2; k++)
                {
                    float sort = r.NextFloat(); if (sort > (nu ? 0.3f : 0.62f)) continue; float2 p = a + n * cote * (Terre.demiDeLEau + r.NextFloat(1.4f, nu ? 3.2f : 6.5f)) + s * r.NextFloat(-3, 3); if (!Terre.Libre(p, 0.9f)) continue;
                    if (nu) Mettre(p, Hauteur(p.x, p.y), Un(buissons), r.NextFloat(0.3f, 0.6f)); else Mettre(p, Hauteur(p.x, p.y), r.NextFloat() < 0.4f ? Un(saules) : r.NextFloat() < 0.66f ? Un(buissons) : Un(frenes), r.NextFloat(0.45f, 0.95f));
                }
            }

            // Des arbres seuls et des haies, au-delà du champ ; dans le champ, quelques-uns, loin du milieu.
            for (int k = 0; k < 3400; k++)
            {
                float2 p = r.NextFloat2(-ReliefDeBataille.DEMI + 20, ReliefDeBataille.DEMI - 20); float dehors = Dehors(p), tache = noise.snoise(p * 0.009f) + 0.6f * noise.snoise(p * 0.037f + 5); if (dehors < 0 ? math.length(p) < 330 || tache < 0.95f || r.NextFloat() > 0.3f : tache < 0.3f) continue;
                if (!Terre.Libre(p, 3)) continue; Mettre(p, Hauteur(p.x, p.y), tache > 0.8f ? r.NextFloat() < 0.5f ? Un(hetres) : Un(frenes) : Un(buissons), r.NextFloat(0.65f, 1.1f));
            }

            // Les bois d'alentour, là où le lointain en porte.
            for (float z = -AU_LOIN; z < AU_LOIN; z += ECART)
                for (float x = -AU_LOIN; x < AU_LOIN; x += ECART)
                {
                    float2 p = new float2(x, z) + r.NextFloat2(0, ECART); if (Dehors(p) < 12) continue; bool dedans = math.cmax(math.abs(p)) < ReliefDeBataille.DEMI - 1; float part = dedans ? Couvert(p.x, p.y) : lointain.Bois(p.x, p.y); if (r.NextFloat() > part * 0.95f - 0.12f || !Terre.Libre(p, 2)) continue;
                    float h = dedans ? Hauteur(p.x, p.y) : lointain.Sol(p.x, p.y) - 0.5f; Mettre(p, h, DuBois(p, h), r.NextFloat(0.82f, 1.3f));
                }
        }
    }
}
