using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Un plancher d'échafaudage : son milieu, et de quel côté est le mur. `vu` : la part de l'échafaudage à partir de laquelle il porte ;
    // `du`, `au` : les parts du mur entre lesquelles c'est de là qu'on le monte. `travee` : le rang de la sienne, d'un bout à l'autre de l'échafaudage.
    public struct Plancher { public float3 ou; public float2 mur; public float vu, du, au; public int travee; }

    // Un chantier tel que le décor le dresse : ce qu'il faut en savoir pour y placer ses ouvriers. Une maison n'a qu'un corps dans `murs`,
    // sa façade du côté de z = 0 ; un grand ouvrage, un par pièce.
    public sealed class ChantierDresse
    {
        public string ouvrage, etape; public int lot = -1; public long identifiant = -1; public bool debout, amenagement, puits; // la maison qu'il change est encore debout ; il n'en refait que le dedans ; il creuse un puits
        public readonly List<Emprise> aires = new List<Emprise>(), murs = new List<Emprise>(); public readonly List<Plancher> planchers = new List<Plancher>();
        public readonly List<(string piece, float2 ou, float cap, float taille)> objets = new List<(string, float2, float, float)>(); // les tas qui ont de la matière, les chevalets, les grues

        int travees;
        // Les planchers d'un échafaudage posé là. `mur` : d'où à où monte le mur qu'il sert, `bois` : d'où à où il monte lui-même, en
        // hauteurs du monde.
        public void Echafauder(MaisonComposee echafaud, float3 ou, float lacet, float2 mur, float2 bois)
        {
            math.sincos(math.radians(lacet), out float s, out float c); var rangs = new Dictionary<int2, List<Plancher>>(); var ordre = new List<List<Plancher>>(); // du bas en haut, un rang de perches après l'autre
            foreach (var (p, cote) in echafaud.planchers)
            {
                var q = new Plancher { ou = ou + new float3(p.x * c + p.z * s, p.y, -p.x * s + p.z * c), mur = new float2(cote.x * c + cote.y * s, -cote.x * s + cote.y * c) }; var cle = (int2)math.round(q.ou.xz * 10); if (!rangs.TryGetValue(cle, out var l)) ordre.Add(rangs[cle] = l = new List<Plancher>()); l.Add(q);
            }
            for (int rang = 0; rang < ordre.Count; rang++)
            {
                var l = ordre[rang];
                l.Sort((a, b) => a.ou.y.CompareTo(b.ou.y)); float Part(float h) => math.saturate(math.unlerp(mur.x, mur.y, h));
                // On monte le mur du plancher juste sous ses pieds ; ses premières assises, du plus bas.
                for (int k = 0; k < l.Count; k++) { var q = l[k]; q.travee = travees + rang; q.vu = math.saturate(math.unlerp(bois.x, bois.y, q.ou.y + 0.15f)); q.du = k == 0 ? 0 : Part(q.ou.y + 0.25f); q.au = k + 1 < l.Count ? Part(l[k + 1].ou.y + 0.25f) : 2; planchers.Add(q); }
            }
            travees += ordre.Count;
        }
    }

    // Où se tiennent les ouvriers d'un chantier, d'après l'étape où le monde le dit : ils creusent et maçonnent les fondations, équarrissent
    // et scient la charpente, montent l'échafaudage, puis les murs de plancher en plancher, puis couvrent. Autour d'une maison encore debout,
    // ils creusent dehors ; quand on n'en refait que le dedans, ils préparent les pièces devant et y entrent. Combien ils sont vient du monde.
    public static class OuvriersDeLaCite
    {
        const int FONDATIONS = 0, CHARPENTE = 1, ECHAFAUDAGE = 2, MURS = 3, TOIT = 4;
        // De combien chaque geste atteint devant soi : d'après les gestes cuits du corps.
        const float MASSE = 0.72f, TRUELLE = 0.5f, PIC = 0.94f, SCIE = 0.95f, PERCHE = 1.15f, ECHELLE = 1.2f; // la perche, du mur ; le pied d'une échelle, du milieu du plancher
        const float COUDES = 0.8f; // entre deux hommes à l'ouvrage

        public static ChantierVu Placer(ChantierDresse d, KitCharge kit, Func<float2, float> sol)
        {
            int etape = d.ouvrage == ClientCite.REPARATION ? MURS : Array.IndexOf(CiteDeMontagne.ETAPES, d.etape); if (etape < 0) throw new ArgumentException("étape inconnue du décor : " + d.etape); bool maison = d.ouvrage == ClientCite.MAISON && !d.puits;
            var v = new ChantierVu { ouvrage = d.ouvrage, etape = d.etape, lot = d.lot, identifiant = d.identifiant, debout = d.debout, amenagement = d.amenagement }; v.aires.AddRange(d.aires); var groupes = new List<List<Halte>>();
            Halte A(float2 ou, float2 vers, string geste, string charge) => new Halte { sorte = "chantier", abord = ou, ou = new float3(ou.x, sol(ou), ou.y), cap = LieuxDeLaCite.Cap(vers), geste = geste, charge = charge, lot = d.lot };
            List<Halte> Groupe() { var l = new List<Halte>(); groupes.Add(l); return l; }
            Emprise Au(string piece, float2 ou, float cap, float taille) { var p = kit.Piece(kit.Rang(piece)); return Emprise.De(ou, cap, new float2(p.bas.x, p.bas.z) * taille, new float2(p.haut.x, p.haut.z) * taille); }

            // Une maison se traverse tant qu'elle n'est que fondations et bois debout ; un mur de pierre arrête dès sa première assise.
            if (!maison || etape >= MURS) v.barres.AddRange(d.murs);
            if (etape >= ECHAFAUDAGE) foreach (var p in d.planchers.Where(p => p.du == 0 && p.vu < 1).GroupBy(p => (int2)math.round(p.ou.xz * 10)).Select(g => g.First())) v.barres.Add(new Emprise { origine = p.ou.xz, sens = new float2(p.mur.y, -p.mur.x), bornes = new float4(-0.8f, -(PERCHE - Ouvrages.DU_MUR) - 0.1f, 0.8f, Ouvrages.DU_MUR) });

            // Autour des matières : ceux qui les façonnent, et par où l'on vient charger.
            var taille = Groupe(); var fendre = Groupe(); var scier = Groupe();
            foreach (var (piece, ou, cap, t) in d.objets)
            {
                var e = Au(piece, ou, cap, t); if (!piece.StartsWith("grue_tete", StringComparison.Ordinal)) v.barres.Add(e); float2 z = new float2(-e.sens.y, e.sens.x), b = e.bornes.xy, h = e.bornes.zw, m = (b + h) / 2; float w = h.x - m.x; bool bois = piece == "grumes" || piece == "equarris";
                if (piece == "chevalets") { foreach (float s in new[] { 1f, -1f }) scier.Add(A(e.Ou(m.x + 0.9f * s, m.y - SCIE * s), z * s, "scier", "scie")); continue; }
                if (!bois && piece != "blocs") continue;
                foreach (float s in new[] { 1f, -1f })
                {
                    float bord = s > 0 ? h.y + 0.42f : b.y - 0.42f; (bois ? fendre : taille).Add(A(e.Ou(m.x + 0.5f * w * s, bord), -z * s, "marteler", bois ? "hache" : "marteau"));
                    v.tas.Add(new Halte { sorte = "tas", abord = e.Ou(m.x - 0.45f * w * s, bord), ou = V(e.Ou(m.x - 0.45f * w * s, bord), sol), cap = LieuxDeLaCite.Cap(-z * s), lot = d.lot });
                }
            }
            // Une échelle pour trois travées, là où rien n'encombre son pied.
            var echelles = d.planchers.GroupBy(p => p.travee / 3).ToDictionary(g => g.Key, g => g.Select(p => p.ou.xz - p.mur * ECHELLE).OrderByDescending(q => v.barres.Count == 0 ? 0 : math.min(1.2f, v.barres.Min(m => m.Distance(q)))).First());
            switch (etape)
            {
                case FONDATIONS:
                    taille.RemoveRange(math.min(2, taille.Count), math.max(0, taille.Count - 2)); if (d.amenagement) break; fendre.Clear(); scier.Clear(); var pics = Groupe(); var truelles = Groupe(); int rang = 0;
                    // Tout autour des murs à venir, un pic, une truelle : d'une maison, le pic est dedans ; d'un mur de pierre, ou d'une maison encore debout, tous sont dehors.
                    foreach (var m in d.murs) foreach (var (p, dehors) in Autour(m, 1.8f)) { bool pic = rang++ % 2 == 0; if (pic && maison && !d.debout) pics.Add(A(p - dehors * PIC, dehors, "piocher", "houe")); else if (pic) pics.Add(A(p + dehors * (PIC - 0.5f), -dehors, "piocher", "houe")); else truelles.Add(A(p + dehors * (TRUELLE - 0.05f), -dehors, "maconner", "pierre")); }
                    break;
                case CHARPENTE:
                    if (!maison) break; var bati = d.murs[0]; var debout = Groupe(); float large = bati.bornes.z, fond = bati.bornes.w; // il frappe un poteau de la façade, ou assemble un bois au milieu de la maison
                    for (int k = 1; k * KitDeMontagne.TRAVEE < large - 0.4f; k += 2) debout.Add(A(bati.Ou(k * KitDeMontagne.TRAVEE, -MASSE), new float2(-bati.sens.y, bati.sens.x), "marteler", "marteau"));
                    for (int k = 0; k < 4; k++) debout.Add(A(bati.Ou(large * (k % 2 == 0 ? 0.3f : 0.7f), fond * (0.22f + 0.2f * k)), bati.sens * (k % 2 == 0 ? 1 : -1), "marteler", "marteau"));
                    break;
                case ECHAFAUDAGE:
                    taille.Clear(); var pieds = Groupe(); var hauts = Groupe(); 
                    foreach (var p in d.planchers)
                    {
                        float2 dehors = -p.mur, le = new float2(p.mur.y, -p.mur.x);
                        if (p.du == 0) pieds.Add(A(p.ou.xz + dehors * (PERCHE - Ouvrages.DU_MUR + MASSE) + le * (KitDeMontagne.TRAVEE / 2), -dehors, "marteler", "marteau"));
                        // Le dernier plancher posé : on y attache la perche du suivant.
                        var h = EnHaut(p, Ouvrages.DU_MUR - (PERCHE - MASSE), dehors, "marteler", "marteau"); h.du = p.vu; h.au = p.vu + 0.34f; hauts.Add(h);
                    }
                    break;
                case MURS:
                    scier.Clear(); var assises = Groupe(); foreach (var p in d.planchers) { var h = EnHaut(p, Ouvrages.DU_MUR - TRUELLE + 0.03f, p.mur, "maconner", "pierre"); h.du = p.du; h.au = p.au + 0.12f; assises.Add(h); }
                    if (assises.Count == 0) foreach (var m in d.murs) foreach (var (p, dehors) in Autour(m, 1.8f)) assises.Add(A(p + dehors * (TRUELLE - 0.05f), -dehors, "maconner", "pierre"));
                    groupes.Add(assises); // deux fois : la plupart montent les murs
                    break;
                case TOIT:
                    taille.Clear(); var egouts = Groupe(); foreach (var p in d.planchers) if (p.au > 1) egouts.Add(EnHaut(p, Ouvrages.DU_MUR - TRUELLE - 0.12f, p.mur, "maconner", null)); groupes.Add(egouts);
                    break;
            }

            // Un groupe après l'autre, et dans chacun un pas premier avec leur nombre : ceux qui manquent laissent un vide partout, pas un seul.
            var files = groupes.Where(g => g.Count > 0).Distinct().ToDictionary(g => g, g => new Queue<Halte>(Repandre(g)));
            while (files.Values.Any(f => f.Count > 0)) foreach (var g in groupes) if (files.TryGetValue(g, out var f) && f.Count > 0) v.postes.Add(f.Dequeue());
            // Où se tiennent ceux qui n'y trouvent pas de place : par terre, dans l'espace libre, à préparer les pièces ; devant une maison, ils
            // débordent sur la rue.
            var au_sol = new List<Halte>(); if (!d.amenagement) foreach (var a in d.aires) for (float z = maison ? -1.9f : 0.9f; z < a.bornes.w; z += 1.9f) for (float x = 0.9f; x < a.bornes.z; x += 1.9f)
            {
                float2 p = a.Ou(x, z); if (v.barres.Any(m => m.Distance(p) < 0.5f) || d.debout && d.murs.Any(m => m.Distance(p) < 0.5f) || v.postes.Any(h => math.distance(h.ou.xz, p) < 1) || v.tas.Any(h => math.distance(h.ou.xz, p) < 1)) continue; float2 vers = a.sens * (((int)(x / 1.9f) + (int)(z / 1.9f)) % 2 == 0 ? 1 : -1); au_sol.Add(etape == FONDATIONS && maison ? A(p, vers, "piocher", "houe") : A(p, vers, "maconner", null));
            }
            // Deux places se touchent : la seconde s'en va.
            var tenues = new Dictionary<int3, List<float3>>(); bool Serre(Halte h)
            {
                var c = (int3)math.floor(h.ou / COUDES); for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) for (int z = -1; z <= 1; z++) if (tenues.TryGetValue(c + new int3(x, y, z), out var l)) foreach (var q in l) if (math.distance(q, h.ou) < COUDES) return true;
                if (!tenues.TryGetValue(c, out var ici)) tenues[c] = ici = new List<float3>(); ici.Add(h.ou); return false;
            }
            v.postes.RemoveAll(Serre); v.tas.RemoveAll(Serre); v.libres.AddRange(Repandre(au_sol)); v.libres.RemoveAll(Serre);
            // Les murs d'une maison se montent aussi de l'intérieur, où la rue ne voit personne.
            if (maison && etape >= MURS && echelles.Count > 0) for (int k = 0; k < 6; k++) v.postes.Add(new Halte { sorte = "dedans", abord = echelles[0], ou = V(echelles[0], sol), dedans = true, lot = d.lot });
            return v;

            // Debout sur un plancher, `avance` vers le mur depuis son milieu ; on y monte de son pied.
            Halte EnHaut(Plancher p, float avance, float2 vers, string geste, string charge)
            {
                float2 ou = p.ou.xz + p.mur * avance; return new Halte { sorte = "échafaudage", abord = echelles[p.travee / 3], ou = new float3(ou.x, p.ou.y + 0.03f, ou.y), cap = LieuxDeLaCite.Cap(vers), geste = geste, charge = charge, echelle = true, lot = d.lot };
            }
        }
        static float3 V(float2 p, Func<float2, float> sol) => new float3(p.x, sol(p), p.y);

        // Les bords d'un mur, un point tous les `pas` mètres, et vers où est son dehors.
        static IEnumerable<(float2 p, float2 dehors)> Autour(Emprise m, float pas)
        {
            float2 b = m.bornes.xy, h = m.bornes.zw, z = new float2(-m.sens.y, m.sens.x);
            foreach (var (de, a, dehors) in new[] { (b, new float2(h.x, b.y), -z), (new float2(h.x, b.y), h, m.sens), (h, new float2(b.x, h.y), z), (new float2(b.x, h.y), b, -m.sens) })
            {
                float l = math.distance(de, a); int n = (int)math.floor(l / pas); for (int k = 0; k < n; k++) { float2 q = math.lerp(de, a, (k + 0.5f) / n); yield return (m.Ou(q.x, q.y), dehors); }
            }
        }

        static IEnumerable<Halte> Repandre(List<Halte> l)
        {
            int n = l.Count, pas = math.max(1, (int)(n * 0.382f)); while (n > 1 && Pgcd(pas, n) != 1) pas++; for (int k = 0, i = 0; k < n; k++, i = (i + pas) % n) yield return l[i];
        }
        static int Pgcd(int a, int b) => b == 0 ? a : Pgcd(b, a % b);
    }
}
