using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Les rues d'une place telles que le monde les trace. Un point s'y trouve, un chemin s'y suit d'une voie à l'autre ; rien ne passe ailleurs.
    public sealed class Voirie
    {
        readonly float2[][] points; readonly float[] longueurs, largeurs; readonly GenreDeVoie[] genres; readonly int2[] bouts; readonly List<float2> noeuds = new List<float2>(); readonly List<List<int>> autour = new List<List<int>>();
        public int Nombre => points.Length; public GenreDeVoie Genre(int voie) => genres[voie]; public float Largeur(int voie) => largeurs[voie];

        public Voirie(IReadOnlyList<VoieDePlace> voies)
        {
            int n = voies.Count; if (n == 0) throw new InvalidOperationException("une place sans rue"); points = new float2[n][]; longueurs = new float[n]; largeurs = new float[n]; genres = new GenreDeVoie[n]; bouts = new int2[n]; var rangs = new Dictionary<int2, int>();
            int Noeud(float2 p) { var c = (int2)math.round(p * 10); if (rangs.TryGetValue(c, out int k)) return k; k = noeuds.Count; rangs[c] = k; noeuds.Add(p); autour.Add(new List<int>()); return k; }
            for (int v = 0; v < n; v++)
            {
                var l = voies[v].Points; if (voies[v].Rang != v || l.Length < 2) throw new InvalidOperationException("la voie " + v + " de la place est mal tracée"); points[v] = Array.ConvertAll(l, q => new float2(q.x, q.y)); for (int k = 1; k < l.Length; k++) longueurs[v] += math.distance(points[v][k - 1], points[v][k]);
                largeurs[v] = voies[v].Largeur; genres[v] = voies[v].Genre; bouts[v] = new int2(Noeud(points[v][0]), Noeud(points[v][l.Length - 1])); autour[bouts[v].x].Add(v); autour[bouts[v].y].Add(v);
            }
        }

        // Le point d'une voie le plus proche de `p` : à combien de son début, et à quelle distance. Une voie négative : celle, de toutes, qui passe le plus près.
        public (int voie, float s, float loin) Pres(float2 p, int voie = -1)
        {
            var mieux = (voie, s: 0f, loin: float.MaxValue); for (int v = math.max(0, voie); v < (voie >= 0 ? voie + 1 : points.Length); v++)
            {
                float s = 0; var l = points[v]; for (int k = 0; k + 1 < l.Length; k++) { float2 e = l[k + 1] - l[k]; float w = math.length(e); if (w < 1e-4f) continue; float t = math.clamp(math.dot(p - l[k], e) / w, 0, w), d = math.distance(p, l[k] + e / w * t); if (d < mieux.loin) mieux = (v, s + t, d); s += w; }
            }
            return mieux;
        }
        public float2 Ou(int voie, float s) { var l = points[voie]; for (int k = 0; k + 1 < l.Length; k++) { float w = math.distance(l[k], l[k + 1]); if (s <= w || k + 2 == l.Length) return math.lerp(l[k], l[k + 1], w < 1e-4f ? 0 : math.saturate(s / w)); s -= w; } return l[0]; }

        static void Joindre(List<float2> fil, float2 p) { if (fil.Count == 0 || math.distance(fil[fil.Count - 1], p) > 0.05f) fil.Add(p); }
        // Le bout d'une voie de `de` à `a` mètres de son début, dans ce sens-là.
        void Longer(int voie, float de, float a, List<float2> fil)
        {
            var l = points[voie]; Joindre(fil, Ou(voie, de)); float s = 0; if (de <= a) { for (int k = 1; k + 1 < l.Length; k++) { s += math.distance(l[k - 1], l[k]); if (s > de && s < a) Joindre(fil, l[k]); } }
            else { s = longueurs[voie]; for (int k = l.Length - 2; k > 0; k--) { s -= math.distance(l[k + 1], l[k]); if (s < de && s > a) Joindre(fil, l[k]); } }
            Joindre(fil, Ou(voie, a));
        }

        // Ajoute à `fil` le plus court chemin de `a`, sur la voie `va`, à `b`, sur la voie `vb`, ses deux bouts compris. Rend sa longueur ; −1 si rien n'y mène.
        public float Aller(int va, float2 a, int vb, float2 b, List<float2> fil)
        {
            float sa = Pres(a, va).s, sb = Pres(b, vb).s; if (va == vb) { Longer(va, sa, sb, fil); return math.abs(sb - sa); }
            int n = noeuds.Count; var loin = new float[n]; var par = new int[n]; var vus = new bool[n]; for (int k = 0; k < n; k++) { loin[k] = float.MaxValue; par[k] = -1; } loin[bouts[va].x] = sa; loin[bouts[va].y] = math.min(loin[bouts[va].y], longueurs[va] - sa);
            float Reste(int noeud) => math.min(noeud == bouts[vb].x ? sb : float.MaxValue, noeud == bouts[vb].y ? longueurs[vb] - sb : float.MaxValue);
            while (true)
            {
                int ici = -1; for (int k = 0; k < n; k++) if (!vus[k] && loin[k] < float.MaxValue && (ici < 0 || loin[k] < loin[ici])) ici = k; if (ici < 0) break; vus[ici] = true;
                foreach (int v in autour[ici]) { int la = bouts[v].x == ici ? bouts[v].y : bouts[v].x; if (loin[ici] + longueurs[v] < loin[la]) { loin[la] = loin[ici] + longueurs[v]; par[la] = v; } }
            }
            int but = -1; float total = float.MaxValue; foreach (int k in new[] { bouts[vb].x, bouts[vb].y }) if (loin[k] < float.MaxValue && loin[k] + Reste(k) < total) { total = loin[k] + Reste(k); but = k; } if (but < 0) return -1;
            var suite = new List<int>(); int noeud = but; while (par[noeud] >= 0) { int v = par[noeud]; suite.Add(v); noeud = bouts[v].x == noeud ? bouts[v].y : bouts[v].x; } suite.Reverse();
            Longer(va, sa, noeud == bouts[va].x && (noeud != bouts[va].y || sa <= longueurs[va] - sa) ? 0 : longueurs[va], fil); foreach (int v in suite) { bool droit = bouts[v].x == noeud; Longer(v, droit ? 0 : longueurs[v], droit ? longueurs[v] : 0, fil); noeud = droit ? bouts[v].y : bouts[v].x; }
            Longer(vb, but == bouts[vb].x && (but != bouts[vb].y || sb <= longueurs[vb] - sb) ? 0 : longueurs[vb], sb, fil); return total;
        }

        // Ajoute à `fil`, depuis `p` sur cette voie, ce qui continue vers `vers` sur `longueur` mètres : à chaque carrefour, la rue qui tourne le moins. S'arrête au fond d'une impasse.
        public void Prolonger(int voie, float2 p, float2 vers, float longueur, List<float2> fil)
        {
            float s = Pres(p, voie).s; bool droit = math.dot(Ou(voie, math.min(longueurs[voie], s + 1)) - Ou(voie, math.max(0, s - 1)), vers) >= 0;
            for (int garde = 0; garde < 40 && longueur > 0.05f; garde++)
            {
                float bout = droit ? longueurs[voie] : 0, reste = math.abs(bout - s); if (reste >= longueur) { Longer(voie, s, droit ? s + longueur : s - longueur, fil); return; }
                Longer(voie, s, bout, fil); longueur -= reste; int noeud = droit ? bouts[voie].y : bouts[voie].x; float2 allant = Sens(voie, droit, true); int suivante = -1; float mieux = -0.35f;
                foreach (int v in autour[noeud]) { if (v == voie) continue; bool d = bouts[v].x == noeud; float c = math.dot(allant, Sens(v, d, false)); if (c > mieux) { mieux = c; suivante = v; } } if (suivante < 0) return;
                voie = suivante; droit = bouts[voie].x == noeud; s = droit ? 0 : longueurs[voie];
            }
        }
        // Vers où l'on va au bout d'une voie, ou à son entrée, quand on la prend dans ce sens.
        float2 Sens(int voie, bool droit, bool auBout) { var l = points[voie]; bool fin = droit == auBout; float2 d = fin ? l[l.Length - 1] - l[l.Length - 2] : l[1] - l[0]; return math.normalizesafe(droit ? d : -d); }
    }
}
