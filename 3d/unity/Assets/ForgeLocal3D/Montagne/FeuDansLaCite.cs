using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Le feu dans la cité. La maison que le monde dit brûlée du jour flambe : son toit se perce, ses ouvertures rougeoient, sa fumée monte.
    // Le lendemain elle s'effondre, et il en reste une ruine noire, qui fume et refroidit, puis grisonne et verdit avec les mois, jusqu'à ce qu'un
    // chantier la déblaie. Quelle maison, et depuis combien de jours : le monde le dit ; ici, seulement le temps de le voir.
    public sealed partial class CiteDeMontagne
    {
        const float FLAMBE = 8, CHUTE = 3.4f, DEBLAIE = 2;  // en secondes : ce qu'une maison brûle au moins sous nos yeux, ce qu'elle met à tomber, ce qu'une ruine met à partir
        const float BRAISE = 4, FUME = 9, PALIT = 600, VERDIT = 60, ENVAHIE = 540; // en jours : ce que durent la braise, la fumée, le plus noir de la suie ; quand l'herbe y vient, quand elle a tout pris
        const long DU_JOUR = 1;                             // le monde sert un feu dès le lendemain matin

        sealed class Brulee
        {
            public RuineLue lue; public LotDuSite lot; public Batiment restes; public Brasier brasier; public ReliefDuSite.Aire aire; public float pied; public bool deblayee;
            public readonly List<(Batiment b, Func<float, float, float, (Vector4 montee, Vector4 feu)> allure)> maison = new List<(Batiment, Func<float, float, float, (Vector4, Vector4)>)>(); // ce qui en est debout : son allure d'après ce qui a brûlé, ce qui est tombé, et la force des flammes
            public float seconde, chute = 1, force, epais, noire, part;
        }
        readonly SortedDictionary<int, Brulee> brulees = new SortedDictionary<int, Brulee>(); readonly List<Brulee> deblais = new List<Brulee>();

        // La maison qui se tenait sur ce lot et qui a brûlé ; nul si rien n'y est en ruine.
        public RuineLue RuineSur(int lot) => brulees.TryGetValue(lot, out var q) ? q.lue : null;
        public int Flambent => brulees.Values.Count(q => q.maison.Count > 0);

        // Une ruine reste jusqu'à ce qu'on y creuse les fondations d'une autre maison.
        static bool Deblayee(CiteLue c, int lot) => c.Chantiers.Any(x => x.Ouvrage == ClientCite.MAISON && x.Lot == lot && x.Etapes[FONDATIONS].Part > 0);

        // Accorde les ruines à celles que le monde sert : vrai si l'une paraît ou s'en va. `zones` : les sols qui changent.
        bool AccorderLesRuines(CiteLue neuve, List<Rect> zones)
        {
            bool change = false; var la = neuve.Ruines.Where(r => !Deblayee(neuve, r.Lot)).ToDictionary(r => r.Lot); foreach (var r in neuve.Ruines) change |= debout.Remove(r.Lot);
            foreach (var q in brulees.Values.Where(q => !la.TryGetValue(q.lot.Rang, out var r) || r.Tick != q.lue.Tick).ToList())
            {
                brulees.Remove(q.lot.Rang); q.deblayee = true; if (q.restes != null) q.restes.passager = true; deblais.Add(q); zones.Add(Autour(q.aire)); change = true;
            }
            foreach (var r in la.Values)
            {
                if (brulees.TryGetValue(r.Lot, out var q)) { q.lue = r; continue; }
                var l = Bati(r.Lot, r.Usage, r.Niveau, r.Etages); brulees[r.Lot] = new Brulee { lue = r, lot = l, aire = AireDUneMaison(l) }; zones.Add(Autour(brulees[r.Lot].aire)); change = true;
            }
            return change;
        }

        // Dresse ce qu'il reste d'une maison et, tant qu'elle flambe, la maison elle-même. `dAvance` : la cité se dresse, une ruine de la
        // veille y est déjà tombée.
        void Incendier(Brulee q, bool dAvance)
        {
            var l = q.lot; var f = Fiche(l, l.Niveau, voisins, Sol, ATerre, enseignes); var m = CompositionDeMaison.Composer(ville.Kit, f); var ou = new Vector3(l.A.x, Seuil(l, Sol), l.A.y); float lacet = Lacet(P(l.Vers)), y = ou.y, mur = y + m.hauteurDuMur, faite = y + m.hauteurDuFaite; q.pied = y;
            q.restes = ville.Elever(Ouvrages.Ruine(ville.Kit, Graine(l.Rang, 81), f, m), f.sol, ou, lacet, "Ruine " + l.Rang, true); ville.MettreEnChantier(q.restes); q.restes.passager = false; q.restes.ouvrage = ClientCite.MAISON; q.restes.lot = l.Rang;
            bool flambe = !dAvance || q.lue.IlYAJours <= DU_JOUR; q.chute = flambe ? 0 : 1; if (dAvance) { q.seconde = FLAMBE * 0.6f; q.force = flambe ? 1 : 0; q.epais = Fumante(q); q.noire = Noire(q); }
            if (flambe)
            {
                var parts = CompositionDeMaison.Demonter(ville.Kit, f, m); Vector4 Bris(float x, float suie, float braise, float dedans) => new Vector4(x, suie, braise, dedans);
                void Part(MaisonComposee p, string quoi, Func<float, float, float, (Vector4, Vector4)> allure) { if (p.poses.Count == 0) return; var b = ville.Elever(p, f.sol, ou, lacet, "Incendie " + l.Rang + " " + quoi, true); ville.MettreEnChantier(b); b.ouvrage = ClientCite.MAISON; b.lot = l.Rang; q.maison.Add((b, allure)); }
                float Tombe(float c, float bas) => math.lerp(faite + 2.6f, bas, math.smoothstep(0.1f, 1, c));
                Part(parts.couverture, "couverture", (b, c, feu) => (Egale(math.lerp(math.lerp(faite + 2.8f, math.lerp(mur, faite, 0.25f), b), y - 4, math.saturate(c * 1.7f))), Bris(1 + 1.4f * b, 0.2f + 0.8f * b, feu, feu)));
                Part(parts.ossature, "ossature", (b, c, feu) => (Egale(Tombe(c, y - 1)), Bris(0.5f + 1.3f * c, 0.45f + 0.55f * b, feu, feu)));
                Part(parts.pans, "pans", (b, c, feu) => (Egale(Tombe(c, y - 1.5f)), Bris(0.4f + 1.6f * c, 0.15f + 0.75f * b, feu * 0.7f, feu)));
                Part(parts.murs, "murs", (b, c, feu) => (Egale(Tombe(c, y - 2)), Bris(0.4f + 1.6f * c, 0.1f + 0.7f * b, feu * 0.5f, feu)));
            }
            if (!flambe && q.epais < 0.01f) return;

            // Le feu sort par les ouvertures et par le toit ; de ses foyers les plus hauts monte la fumée.
            var tour = Quaternion.Euler(0, lacet, 0); Vector3 Au(float3 p) => ou + tour * (Vector3)p; var r = new Unity.Mathematics.Random(Graine(l.Rang, 82)); var foyers = new List<Vector3>(); var panaches = new List<Vector3>();
            foreach (var p in m.poses)
            {
                var piece = ville.Kit.Piece(p.piece); if (!piece.nom.Contains("fenetre") && !piece.nom.Contains("porte") && !piece.nom.Contains("echoppe") || r.NextFloat() < 0.4f || foyers.Count >= 7) continue;
                math.sincos(p.angle, out float s, out float c); float3 le = new float3(c, 0, -s) * ((piece.bas.x + piece.haut.x) / 2 * p.echelle.x), dehors = new float3(-s, 0, -c) * 0.15f; foyers.Add(Au(p.ou + le + dehors + new float3(0, 1.35f, 0)));
            }
            float w = f.largeur, d = f.profondeur; int n = math.clamp((int)math.round(w * d / 9), 4, 9);
            for (int k = 0; k < n; k++)
            {
                float u = (k + 0.5f) / n, v = math.frac(k * 0.618f + r.NextFloat() * 0.2f); float2 q2 = f.pignonSurRue ? new float2(math.lerp(0.22f, 0.78f, v) * w, u * d) : new float2(u * w, math.lerp(0.22f, 0.78f, v) * d);
                float toit = CompositionDeMaison.HauteurDuToit(f.pignonSurRue ? w : d, f.pignonSurRue ? q2.x : q2.y); var foyer = Au(new float3(q2.x, m.hauteurDuMur + math.min(toit, m.hauteurDuFaite - m.hauteurDuMur) * r.NextFloat(0.3f, 0.75f), q2.y)); foyers.Add(foyer); if (k % 2 == 0) panaches.Add(foyer + Vector3.up * 1.4f);
            }
            var eclats = new[] { Au(new float3(w / 2, m.hauteurDuMur * 0.55f, -2.4f)), Au(new float3(w / 2, m.hauteurDuFaite + 1, d / 2)), Au(new float3(w / 2, m.hauteurDuMur * 0.6f, d + 2)) };
            q.brasier = new Brasier(ville.reglages, transform, foyers, panaches, eclats, y + 0.35f);
        }

        // Une maison qu'un assaut vient d'incendier : elle flambe tant qu'on se bat. `dAvance` : elle brûlait déjà quand on est arrivé.
        public void Embraser(int lot, bool dAvance)
        {
            if (brulees.ContainsKey(lot) || !debout.TryGetValue(lot, out var l)) return; var q = brulees[lot] = new Brulee { lue = new RuineLue { Lot = lot, Usage = l.Usage, Niveau = l.Niveau, Etages = l.Etages, IlYAJours = DU_JOUR }, lot = l, aire = AireDUneMaison(l) }; debout.Remove(lot); Incendier(q, dAvance); Oter(lot);
        }

        static float Fumante(Brulee q) => q.chute < 1 ? 1 : 0.85f * math.saturate(1 - (q.lue.IlYAJours - DU_JOUR) / FUME);
        // De 0, noire comme au lendemain du feu, à 1, grise et prise par l'herbe.
        public static float Age(double jours) => math.smoothstep(VERDIT, ENVAHIE, (float)jours);
        static float Noire(Brulee q) => q.chute < 1 ? 1 : 0.5f * math.saturate(1 - (q.lue.IlYAJours - DU_JOUR) / 3f);

        // Le temps de voir ce que le monde a dit : le feu prend, dure tant que dure son jour, puis la maison tombe.
        void Bruler(float duree)
        {
            foreach (var q in brulees.Values)
            {
                if (q.restes == null) continue; bool debout = q.maison.Count > 0, passe = q.lue.IlYAJours > DU_JOUR;
                if (debout) { q.seconde = math.min(q.seconde + duree, FLAMBE); if (passe && q.seconde >= FLAMBE) q.chute = math.min(1, q.chute + duree / CHUTE); }
                q.force = Mathf.MoveTowards(q.force, debout ? 1 : q.lue.IlYAJours <= DU_JOUR + 1 ? 0.3f : 0, duree * (debout ? 0.45f : 0.3f)); q.epais = Mathf.MoveTowards(q.epais, Fumante(q), duree * 0.5f); q.noire = Mathf.MoveTowards(q.noire, Noire(q), duree * 0.25f);
                float brule = q.seconde / FLAMBE, jours = q.lue.IlYAJours, braise = math.max(debout ? q.chute : 0, math.saturate(1 - (jours - DU_JOUR) / BRAISE));
                foreach (var (b, allure) in q.maison) { var (montee, feu) = allure(brule, q.chute, q.force); ville.Monter(b, montee, feu); }
                ville.Monter(q.restes, Egale(debout ? math.lerp(q.pied - 3, q.pied + 6, math.saturate(q.chute * 1.5f - 0.35f)) : -RIEN), new Vector4(0, math.lerp(0.97f, 0.62f, math.saturate(jours / PALIT)), braise, -Age(q.lue.IlYAJours)));
                if (debout && q.chute >= 1) { foreach (var (b, _) in q.maison) ville.Retirer(b); q.maison.Clear(); }
                Enfumer(q);
            }
            for (int i = deblais.Count - 1; i >= 0; i--)
            {
                var q = deblais[i]; q.part += duree / DEBLAIE; q.force = q.epais = math.max(0, q.epais - duree); Enfumer(q); if (q.restes != null) ville.Monter(q.restes, Egale(math.lerp(q.pied + 4.5f, q.pied - 1.5f, q.part)), new Vector4(0, 0.7f, 0, -Age(q.lue.IlYAJours)));
                if (q.part < 1) continue; foreach (var (b, _) in q.maison) ville.Retirer(b); if (q.restes != null) ville.Retirer(q.restes); q.brasier?.Dispose(); deblais.RemoveAt(i);
            }
        }
        void Enfumer(Brulee q)
        {
            if (q.brasier == null) return; if (q.maison.Count == 0 && q.force <= 0 && q.epais <= 0) { q.brasier.Dispose(); q.brasier = null; return; }
            q.brasier.Dessiner(q.force, q.epais, q.noire, math.smoothstep(0.1f, 0.9f, q.chute));
        }
        void EteindreTout() { foreach (var q in brulees.Values.Concat(deblais)) q.brasier?.Dispose(); }
    }
}
