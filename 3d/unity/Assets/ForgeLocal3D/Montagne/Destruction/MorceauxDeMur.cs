using System;
using System.Collections.Generic;
using Unity.Mathematics;

namespace Forge.Montagne.Destruction
{
    // Un mur rompu en blocs. Chacun garde la maçonnerie que son pan montrait, et découvre son blocage là où il s'est rompu : c'est un volume plein, qui
    // roule sans laisser voir le vide. Un module se rompt seul ; mis bout à bout, ses morceaux sont encore le mur, au joint près.
    public static class MorceauxDeMur
    {
        public struct Morceau { public MaillageEditable maille; public float3 centre; public bool bois; } // la maille est autour de son centre

        const float SOUS_TERRE = 0.3f, RANG = 1.75f, JOINT = 0.002f, BOSSE = 0.17f; // ce qu'il garde sous le sol ; la hauteur d'un rang de blocs ; l'épaisseur où un point est encore sur une coupure ; de combien une cassure bosse

        // Rompt un module de courtine, dans son propre repère : `x` le long du mur, `y` en haut, `z` vers la ville. Un morceau par appel de l'énumérateur : on le reprend quand on veut.
        public static IEnumerable<Morceau> Rompre(KitCharge kit, MaisonComposee module, int niveau, uint graine)
        {
            var r = new Unity.Mathematics.Random(math.max(1u, graine * 2654435761u)); var tout = DecoupeMaillage.ExtraireDuKit(kit, module, niveau, new float4(-1)); Trier(kit, tout, out var pierre, out var bois); byte blocage = (byte)kit.Matieres.Indice("moellons"); var teinte = module.teintes[blocage]; const float LONG = Ouvrages.COURTINE;
            var haut = new Plan(new float3(0, 1, 0), Ouvrages.CHEMIN + 0.02f); Couper(pierre, haut, out var parapet, out var corps); Couper(corps, new Plan(new float3(0, 1, 0), -SOUS_TERRE), out corps, out _); yield return default;
            // Le corps du mur : deux blocs par rang, tantôt d'une seule épaisseur, tantôt le parement devant et le blocage derrière.
            var germes = new List<float3>(); int rangs = (int)math.ceil((Ouvrages.CHEMIN + SOUS_TERRE) / RANG); for (int j = 0; j < rangs; j++) for (int i = 0; i < 2; i++)
                {
                    float3 g = new float3(LONG * (0.25f + 0.5f * i) + r.NextFloat(-0.42f, 0.42f), -SOUS_TERRE + RANG * (j + 0.5f) + r.NextFloat(-0.38f, 0.38f), Ouvrages.EPAISSEUR / 2); if (r.NextFloat() < 0.5f) { germes.Add(g + new float3(0, 0, r.NextFloat(-0.2f, 0.25f))); continue; }
                    germes.Add(new float3(g.xy + r.NextFloat2(-0.2f, 0.2f), Ouvrages.EPAISSEUR * 0.22f)); germes.Add(new float3(g.xy + r.NextFloat2(-0.2f, 0.2f), Ouvrages.EPAISSEUR * 0.8f));
                }
            foreach (var m in Partager(corps, germes, new[] { haut, new Plan(new float3(0, -1, 0), SOUS_TERRE), new Plan(new float3(-1, 0, 0), 0), new Plan(new float3(1, 0, 0), LONG) }, blocage, teinte, r.NextUInt(1, uint.MaxValue))) yield return m;
            // Le parapet, un merlon à la fois.
            germes.Clear(); foreach (float x in new[] { 0.42f, 1.5f, 2.58f }) germes.Add(new float3(x + r.NextFloat(-0.2f, 0.2f), Ouvrages.CHEMIN + r.NextFloat(0.7f, 1.2f), 0.23f));
            foreach (var m in Partager(parapet, germes, new[] { new Plan(new float3(0, -1, 0), -Ouvrages.CHEMIN - 0.02f), new Plan(new float3(-1, 0, 0), 0), new Plan(new float3(1, 0, 0), LONG) }, blocage, teinte, r.NextUInt(1, uint.MaxValue))) yield return m;
            // Son garde-corps, en deux longueurs.
            if (bois.EstVide) yield break; Couper(bois, new Plan(new float3(1, 0, 0), LONG / 2 + r.NextFloat(-0.3f, 0.3f)), out var droite, out var gauche); foreach (var b in new[] { gauche, droite }) if (b.NombreTriangles >= 4) yield return Centrer(b, true);
        }

        // Un plan, et ce qui est au-delà : `n · p > d`.
        readonly struct Plan { public readonly float3 n; public readonly float d; public Plan(float3 n, float d) { this.n = n; this.d = d; } }

        static void Couper(MaillageEditable m, Plan p, out MaillageEditable dela, out MaillageEditable deca) => DecoupeMaillage.CouperParPlan(m, p.n, p.d, 0, default, 0, out dela, out deca);

        static void Trier(KitCharge kit, MaillageEditable m, out MaillageEditable pierre, out MaillageEditable bois)
        {
            pierre = new MaillageEditable(m.sommets.Count, m.triangles.Count); bois = new MaillageEditable(256, 512); var rangs = new int[m.sommets.Count]; for (int i = 0; i < rangs.Length; i++) rangs[i] = -1; var enBois = new bool[MatieresDeMontagne.COUCHES_MAX]; for (int i = 0; i < kit.Matieres.couches.Length; i++) { var f = MatierePhysique.PourId(kit.Matieres.couches[i].id).famille; enBois[i] = f == FamilleMatiere.Bois || f == FamilleMatiere.Toit; }
            foreach (int i in m.triangles) { var vers = enBois[m.sommets[i].etat.r] ? bois : pierre; if (rangs[i] < 0) { rangs[i] = vers.sommets.Count; vers.sommets.Add(m.sommets[i]); } vers.triangles.Add(rangs[i]); }
        }

        // Chaque germe prend ce qui est plus près de lui que des autres. `bords` : les plans où le mur s'arrête déjà, et où il faut le fermer.
        static IEnumerable<Morceau> Partager(MaillageEditable tout, List<float3> germes, Plan[] bords, byte blocage, UnityEngine.Color32 teinte, uint graine)
        {
            var r = new Unity.Mathematics.Random(graine); var plans = new List<Plan>(); var rangs = new List<int>();
            for (int i = 0; i < germes.Count; i++)
            {
                var m = tout; plans.Clear(); rangs.Clear(); for (int j = 0; j < germes.Count; j++) if (j != i) rangs.Add(j); float3 ici = germes[i]; rangs.Sort((a, b) => math.distancesq(germes[a], ici).CompareTo(math.distancesq(germes[b], ici)));
                foreach (int j in rangs) { float3 n = math.normalize(germes[j] - ici); var p = new Plan(n, math.dot(n, (germes[j] + ici) / 2)); if (!Touche(m, p)) continue; plans.Add(p); Couper(m, p, out _, out m); if (m.EstVide) break; }
                if (m.NombreTriangles < 4) continue; if (ReferenceEquals(m, tout)) m = tout.Cloner(); foreach (var p in plans) Fermer(m, p, blocage, teinte, ref r); foreach (var p in bords) Fermer(m, p, blocage, teinte, ref r); yield return Centrer(m, false);
            }
        }
        static bool Touche(MaillageEditable m, Plan p) { foreach (int i in m.triangles) if (math.dot(m.sommets[i].position, p.n) > p.d + JOINT) return true; return false; }

        // Le blocage sur une coupure : l'enveloppe des points où la maçonnerie s'arrête sur ce plan, bosselée au milieu.
        static void Fermer(MaillageEditable m, Plan p, byte blocage, UnityEngine.Color32 teinte, ref Unity.Mathematics.Random r)
        {
            float3 u = math.normalize(math.cross(math.abs(p.n.y) < 0.9f ? new float3(0, 1, 0) : new float3(1, 0, 0), p.n)), v = math.cross(p.n, u); var bord = new List<float2>(); var t = m.triangles;
            for (int k = 0; k + 2 < t.Count; k += 3)
            {
                float3 a = m.sommets[t[k]].position, b = m.sommets[t[k + 1]].position, c = m.sommets[t[k + 2]].position; bool x = Dessus(a, p), y = Dessus(b, p), z = Dessus(c, p); if ((x ? 1 : 0) + (y ? 1 : 0) + (z ? 1 : 0) != 2) continue;
                if (x) bord.Add(new float2(math.dot(a, u), math.dot(a, v))); if (y) bord.Add(new float2(math.dot(b, u), math.dot(b, v))); if (z) bord.Add(new float2(math.dot(c, u), math.dot(c, v)));
            }
            var tour = Enveloppe(bord); int n = tour.Count; if (n < 3) return; float2 milieu = 0; float aire = 0; for (int i = 0; i < n; i++) { float2 a = tour[i], b = tour[(i + 1) % n]; float w = a.x * b.y - b.x * a.y; aire += w; milieu += (a + b) * w; } if (aire < 0.02f) return; milieu /= 3 * aire;
            float bosse = BOSSE * math.min(1, math.sqrt(aire) / 1.5f); float3 Point(float2 q, float sort) => u * q.x + v * q.y + p.n * (p.d + sort); var dedans = new float3[n]; for (int i = 0; i < n; i++) dedans[i] = Point(math.lerp(milieu, tour[i], r.NextFloat(0.45f, 0.7f)), r.NextFloat(-0.6f, 1) * bosse); float3 coeur = Point(milieu, r.NextFloat(-0.4f, 1) * bosse);
            var sombre = new UnityEngine.Color32((byte)(teinte.r * 0.84f), (byte)(teinte.g * 0.79f), (byte)(teinte.b * 0.71f), 235); // le mortier du dedans n'a pas blanchi au soleil
            for (int i = 0; i < n; i++) { int s = (i + 1) % n; float3 a = Point(tour[i], 0), b = Point(tour[s], 0); Triangle(m, a, b, dedans[s], u, v, blocage, sombre, r.NextFloat()); Triangle(m, a, dedans[s], dedans[i], u, v, blocage, sombre, r.NextFloat()); Triangle(m, dedans[i], dedans[s], coeur, u, v, blocage, sombre, r.NextFloat()); }
        }
        static bool Dessus(float3 q, Plan p) => math.abs(math.dot(q, p.n) - p.d) < JOINT;

        static void Triangle(MaillageEditable m, float3 a, float3 b, float3 c, float3 u, float3 v, byte couche, UnityEngine.Color32 teinte, float hasard)
        {
            uint n = DecoupeMaillage.EcrireNormale(math.cross(b - a, c - a)); int k = m.sommets.Count; var etat = new UnityEngine.Color32(couche, (byte)(90 + 70 * hasard), 40, 0); foreach (float3 q in new[] { a, b, c }) { m.sommets.Add(new SommetDuBati { position = q, normale = n, teinte = teinte, uv = new float2(math.dot(q, u), math.dot(q, v)), etat = etat, lieu = new UnityEngine.Color32(255, 97, 0, 0) }); }
            m.triangles.Add(k); m.triangles.Add(k + 1); m.triangles.Add(k + 2);
        }

        // Leur enveloppe convexe, dans le sens direct, sans les points qui ne la plient pas.
        static List<float2> Enveloppe(List<float2> points)
        {
            points.Sort((a, b) => a.x != b.x ? a.x.CompareTo(b.x) : a.y.CompareTo(b.y)); var tour = new List<float2>(); if (points.Count < 3) return tour;
            for (int passe = 0; passe < 2; passe++)
            {
                int debut = tour.Count; for (int i = 0; i < points.Count; i++) { float2 q = points[passe == 0 ? i : points.Count - 1 - i]; while (tour.Count >= debut + 2 && Tourne(tour[^2], tour[^1], q) <= 1e-5f) tour.RemoveAt(tour.Count - 1); if (tour.Count == 0 || math.distancesq(tour[^1], q) > 1e-6f) tour.Add(q); }
                if (tour.Count > 0) tour.RemoveAt(tour.Count - 1);
            }
            for (int i = tour.Count - 1; i >= 0 && tour.Count > 3; i--) { float2 a = tour[(i + tour.Count - 1) % tour.Count], b = tour[(i + 1) % tour.Count]; float2 e = b - a; if (math.abs(e.x * (tour[i].y - a.y) - e.y * (tour[i].x - a.x)) < 0.035f * math.length(e)) tour.RemoveAt(i); }
            return tour;
        }
        static float Tourne(float2 a, float2 b, float2 c) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);

        static Morceau Centrer(MaillageEditable m, bool bois) { float3 bas = float.MaxValue, haut = float.MinValue; foreach (int i in m.triangles) { bas = math.min(bas, m.sommets[i].position); haut = math.max(haut, m.sommets[i].position); } float3 c = (bas + haut) / 2; m.Translater(-c); return new Morceau { maille = m, centre = c, bois = bois }; }
    }
}
