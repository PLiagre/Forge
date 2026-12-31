using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // L'état d'une porte de ville : ses vantaux ouverts, fermés en travers du passage, ou brisés.
    public enum EtatDePorte : byte { Ouverte, Close, Brisee }

    // Un pan de mur tel qu'il se dresse : d'où à où il court, la hauteur de chacun de ses modules, et ce qu'un assaut en a fait.
    public sealed class PanDeMur
    {
        public int rang;                    // dans l'enceinte : celui de son premier sommet, et c'est aussi celui du monde
        public float2 a, b;                 // ses deux sommets ; dehors est à droite, de `a` vers `b`
        public float debut, pas;            // où commence le premier module, depuis `a` ; la longueur d'un module
        public float[] pieds;               // l'altitude du pied de chaque module
        public uint graine; public bool hourde; public string nom, ouvrage;
        public Batiment mur;                // ce qui en tient debout : le pan entier, ou ses deux moignons
        public bool Perce { get; internal set; }
        public int Entames { get; internal set; } // les modules que des pierres ont entamés, du milieu vers les bords
        public bool Entame(int k) { var (g, d) = Rompus(Remparts.BRECHE); return Entames > 0 && math.abs(k - (g + d) / 2f) <= Entames / 2f; }
        public readonly List<Batiment> eboulis = new List<Batiment>(); // ce que sa brèche a laissé à terre

        public float2 Sens => math.normalize(b - a); public float2 Dedans { get { float2 d = Sens; return new float2(-d.y, d.x); } }
        public float Longueur => math.distance(a, b); public float2 Milieu => (a + b) / 2;
        public float Fin => debut + pas * pieds.Length;
        // Les deux modules que rompt une brèche de tant de mètres, au milieu du pan : entre eux, rien ne reste debout. Un pan trop court pour
        // elle garde ses deux bouts.
        public (int gauche, int droite) Rompus(float largeur) { float m = Longueur / 2 - debut; int n = pieds.Length - 1; return (math.clamp((int)math.floor((m - largeur / 2) / pas), 0, n), math.clamp((int)math.floor((m + largeur / 2) / pas), 0, n)); }

        const float MARCHE = 0.45f;         // d'un module au suivant, on monte ou descend une marche sur tant de mètres, de part et d'autre du joint
        // L'altitude de son chemin de ronde à `s` mètres de `a`.
        public float Chemin(float s)
        {
            float x = (s - debut) / pas; int k = math.clamp((int)math.floor(x), 0, pieds.Length - 1), autre = x - k < 0.5f ? math.max(0, k - 1) : math.min(pieds.Length - 1, k + 1); float bord = math.min(x - k, k + 1 - x) * pas;
            return math.lerp((pieds[k] + pieds[autre]) / 2, pieds[k], math.saturate(bord / MARCHE)) + Ouvrages.CHEMIN;
        }
        // Un point de son chemin de ronde : à `s` mètres de `a`, `dedans` mètres derrière sa face extérieure.
        public float2 Ou(float s, float dedans) => a + Sens * s + Dedans * dedans;
    }

    // Une porte de ville : son corps, qu'un assaut n'abat pas, et ses vantaux.
    public sealed class PorteDeMur
    {
        public float2 ou; public Batiment corps, vantaux; public uint graine; public EtatDePorte Etat { get; internal set; } public string nom, ouvrage;
        // Le milieu de son passage, et vers où l'on sort.
        public float2 Milieu { get { var p = corps.objet.transform.TransformPoint(new Vector3(Ouvrages.PORTE_LARGE / 2, 0, Ouvrages.PORTE_PROFONDE / 2)); return new float2(p.x, p.z); } }
        public float2 Dehors { get { var d = corps.objet.transform.rotation * new Vector3(0, 0, -1); return math.normalize(new float2(d.x, d.z)); } }
    }

    // Les murs d'une place, et leurs plaies. Il dresse ce qu'on lui trace, perce le pan et brise la porte que le monde dit abîmés, et les
    // relève quand il les dit réparés. Ni la place d'un mur, ni celle d'une brèche, ni son heure ne se décident ici.
    public sealed class Remparts
    {
        public const float BRECHE = 14;     // la largeur d'une brèche, en mètres : `breche_m` de data/bataille.toml, et un test le vérifie
        readonly VilleDeMontagne ville; readonly Func<float, float, float> sol;

        public Remparts(VilleDeMontagne ville, Func<float, float, float> sol) { this.ville = ville != null ? ville : throw new ArgumentNullException(nameof(ville)); this.sol = sol ?? throw new ArgumentNullException(nameof(sol)); }

        // ---------- Un pan ----------

        // Un mur droit de `a` vers `b`, dehors à droite : des modules de trois mètres environ, chacun à la hauteur de son sol, par
        // ressauts d'un demi-mètre. Nul s'il ne reste rien entre ses deux bouts.
        public PanDeMur Courir(float2 a, float2 b, float debut, float fin, uint graine, bool hourde, string nom, string ouvrage = null)
        {
            float2 d = math.normalize(b - a); float long_ = math.distance(a, b) - debut - fin; int n = (int)math.ceil(long_ / Ouvrages.COURTINE); if (long_ < 0.8f) return null; float pas = long_ / n; float2 o = a + d * debut; var pieds = new float[n];
            for (int k = 0; k < n; k++) { float2 p = o + d * (pas * (k + 0.5f)), g = p - d * pas / 2, e = p + d * pas / 2; pieds[k] = math.round(math.max(sol(p.x, p.y), (sol(g.x, g.y) + sol(e.x, e.y)) / 2) * 2) / 2; }
            var pan = new PanDeMur { a = a, b = b, debut = debut, pas = pas, pieds = pieds, graine = graine, hourde = hourde, nom = nom, ouvrage = ouvrage }; pan.mur = Dresser(pan, Entier(pan), nom); return pan;
        }

        MaisonComposee Entier(PanDeMur p) => Ouvrages.Courtine(ville.Kit, p.pieds.Length, p.graine, k => p.pieds[k] - p.pieds[0], p.hourde, 0, p.Entame);
        // Ses modules, d'une altitude à l'autre, sur sa ligne.
        Batiment Dresser(PanDeMur p, MaisonComposee m, string nom)
        {
            float2 o = p.a + p.Sens * p.debut; var b = ville.Elever(m, new float4(-1, -1, 0, 0), new Vector3(o.x, p.pieds[0], o.y), CiteDeMontagne.Lacet(p.Sens), nom, true); b.objet.transform.localScale = new Vector3(p.pas / Ouvrages.COURTINE, 1, 1); b.ouvrage = p.ouvrage; return b;
        }

        // Montre ce que des pierres en ont déjà fait : plus il lui en reste peu, plus de ses modules sont entamés. Vrai s'il a changé.
        public bool Entamer(PanDeMur p, double reste) { int n = reste >= 1 ? 0 : (int)math.ceil((1 - reste) * 5); if (p.Perce || p.Entames == n) return false; p.Entames = n; ville.Retirer(p.mur); p.mur = Dresser(p, Entier(p), p.nom); return true; }

        // Ouvre une brèche au milieu du pan : ses deux moignons, et l'éboulis entre eux.
        public void Percer(PanDeMur p)
        {
            if (p.Perce) return; p.Perce = true; ville.Retirer(p.mur); var (gauche, droite) = p.Rompus(BRECHE); p.mur = Dresser(p, Ouvrages.CourtineBrisee(ville.Kit, p.pieds.Length, p.graine, k => p.pieds[k] - p.pieds[0], p.hourde, gauche, droite), p.nom + " percé");
            foreach (var (piece, ou, lacet, echelle) in Eboulis(p)) { var b = ville.Disposer(piece, ou, lacet, p.graine, echelle); b.ouvrage = p.ouvrage; p.eboulis.Add(b); }
        }

        // Les modules que sa brèche a emportés, entiers : ce que des maçons remontent, et ce qui tombe d'un bloc quand il cède.
        public Batiment Remonter(PanDeMur p)
        {
            var (gauche, _) = Tombes(p); float2 o = p.a + p.Sens * (p.debut + gauche * p.pas); var mur = ville.Elever(Emporte(p), new float4(-1, -1, 0, 0), new Vector3(o.x, p.pieds[gauche], o.y), CiteDeMontagne.Lacet(p.Sens), p.nom + " relevé", true); mur.objet.transform.localScale = new Vector3(p.pas / Ouvrages.COURTINE, 1, 1); mur.ouvrage = p.ouvrage; return mur;
        }
        public MaisonComposee Emporte(PanDeMur p) { var (gauche, n) = Tombes(p); return Ouvrages.Courtine(ville.Kit, n, p.graine, k => p.pieds[gauche + k] - p.pieds[gauche], p.hourde, gauche); }
        static (int gauche, int n) Tombes(PanDeMur p) { var (g, d) = p.Rompus(BRECHE); return (g, d - g + 1); }

        // Relève le pan entier.
        public void Relever(PanDeMur p) { if (!p.Perce) return; p.Perce = false; p.Entames = 0; ville.Retirer(p.mur); foreach (var b in p.eboulis) ville.Retirer(b); p.eboulis.Clear(); p.mur = Dresser(p, Entier(p), p.nom); }

        // Ce qu'un pan laisse en tombant : l'éboulis au milieu, des pierres alentour. Le même pan laisse toujours les mêmes.
        IEnumerable<(string piece, Vector3 ou, float lacet, float echelle)> Eboulis(PanDeMur p)
        {
            var r = new Unity.Mathematics.Random(math.max(1u, p.graine * 747796405u)); float lacet = CiteDeMontagne.Lacet(p.Sens); Vector3 Au(float2 q, float enterre) => new Vector3(q.x, sol(q.x, q.y) - enterre, q.y); yield return ("eboulis_" + (p.graine & 1), Au(p.Milieu, 0.05f), lacet, 1);
            for (int k = 0; k < 15; k++)
            {
                float x = r.NextFloat(-1, 1) * (BRECHE / 2 + 3), z = r.NextFloat() < 0.62f ? -r.NextFloat(3.5f, 11.5f) : r.NextFloat(5, 9.5f); if (Hauteur(x, z) > 0.5f) continue; yield return ("gravats_" + r.NextInt(3), Au(p.Milieu + p.Sens * x + p.Dedans * z, 0.04f), r.NextFloat(0, 360), r.NextFloat(0.55f, 1.15f));
            }
        }

        // Ce qu'un éboulis ajoute au sol, à `x` mètres du milieu de sa brèche le long du mur et `z` mètres derrière sa face : la même
        // bosse que ses deux pièces, dans `siege.py`.
        public static float Hauteur(float x, float z)
        {
            float2 u = new float2(x / 8.5f, (z - 0.9f) / (z < 0.9f ? 7.5f : 5.5f)); if (math.cmax(math.abs(u)) >= 1) return 0; float2 s = 1 - u * u; return 1.9f * s.x * s.x * s.y * s.y;
        }

        // ---------- Une porte ----------

        // Les vantaux d'une porte, dans l'état qu'on lui veut. Son corps est déjà dressé, sans eux.
        public PorteDeMur Garnir(Batiment corps, float2 ou, uint graine, string nom, EtatDePorte etat = EtatDePorte.Ouverte) { var p = new PorteDeMur { ou = ou, corps = corps, graine = graine, nom = nom, ouvrage = corps.ouvrage }; p.vantaux = Pendre(p, etat); return p; }
        public void Regler(PorteDeMur p, EtatDePorte etat) { if (p.Etat == etat) return; var avant = p.vantaux; p.vantaux = Pendre(p, etat); ville.Retirer(avant); }
        Batiment Pendre(PorteDeMur p, EtatDePorte etat) { p.Etat = etat; var t = p.corps.objet.transform; var b = ville.Elever(Ouvrages.Vantaux(ville.Kit, p.graine, etat), new float4(-1), t.position, t.eulerAngles.y, p.nom + ", vantaux", true); b.ouvrage = p.ouvrage; return b; }
    }
}
