using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Les murs de la cité et ce qu'un assaut en a fait. Le pan que le monde dit tombé est à terre, la porte qu'il dit brisée l'est, à
    // l'endroit où il le dit, jusqu'à ce qu'un chantier les relève. Une bataille s'y livre avec les mêmes murs, et les blesse par ici.
    public sealed partial class CiteDeMontagne
    {
        Remparts remparts; readonly List<PanDeMur> pans = new List<PanDeMur>(); readonly List<PorteDeMur> portes = new List<PorteDeMur>();
        public IReadOnlyList<PanDeMur> Pans => pans;

        // Le pan de ce rang ; nul quand deux portes trop proches n'en laissent rien.
        public PanDeMur PanDeVille(int rang) => pans.Find(p => p.rang == rang);
        // Les portes dans l'ordre où le monde les compte : celles de l'enceinte telles que le site les nomme, puis celle du château.
        public int NombreDePortes => (EtapeDeLEnceinte > 0 ? Site.Enceintes[EtapeDeLEnceinte - 1].Portes.Count : 0) + portes.Count(q => q.ouvrage == ClientCite.FORTERESSE);
        public PorteDeMur PorteDeVille(int rang)
        {
            var e = EtapeDeLEnceinte > 0 ? Site.Enceintes[EtapeDeLEnceinte - 1] : null; if (e != null && rang < e.Portes.Count) return portes.Find(q => q.ouvrage == ClientCite.ENCEINTE && math.distance(q.ou, P(e.Portes[rang].ou)) < 1);
            return rang == (e?.Portes.Count ?? 0) ? portes.Find(q => q.ouvrage == ClientCite.FORTERESSE) : null;
        }

        // Accorde les murs à ce que le monde en dit : vrai si un pan tombe ou se relève, si une porte se brise, se répare, s'ouvre ou se ferme. Celles de la ville restent closes
        // tant que l'ennemi est devant ; un pan que ses machines battaient tombe sous les yeux de qui la visite.
        bool AccorderLesPlaies(CiteLue neuve)
        {
            bool change = false; double Reste(string genre, int rang) => neuve.Degats.Where(d => d.Genre == genre && d.Rang == rang).Select(d => d.Reste).DefaultIfEmpty(1).Min();
            foreach (var p in pans) { double reste = Reste(ClientCite.PAN, p.rang); if (Percer(p, reste <= 0)) { change = true; if (Chutes != null) if (p.Perce) Chutes.Tomber(p); else Chutes.Oublier(p); } change |= Entamer(p, reste); }
            for (int k = 0; k < NombreDePortes; k++) change |= Regler(k, Reste(ClientCite.PORTE, k) <= 0 ? EtatDePorte.Brisee : neuve.Siege != null && PorteDeVille(k)?.ouvrage == ClientCite.ENCEINTE ? EtatDePorte.Close : EtatDePorte.Ouverte); return change;
        }

        // Fait tomber ce pan, ou le relève : vrai s'il a changé.
        public bool Percer(PanDeMur p, bool perce) { if (p.Perce == perce) return false; var avant = p.mur; if (perce) remparts.Percer(p); else remparts.Relever(p); Echanger(enceinte, avant, p.mur); return true; }
        // Montre ce qu'il lui reste, tant qu'il tient : vrai s'il a changé.
        public bool Entamer(PanDeMur p, double reste) { var avant = p.mur; if (!remparts.Entamer(p, reste)) return false; Echanger(enceinte, avant, p.mur); return true; }
        // Ouvre, ferme ou brise cette porte : vrai si elle a changé.
        public bool Regler(int rang, EtatDePorte etat) { var q = PorteDeVille(rang); if (q == null || q.Etat == etat) return false; var avant = q.vantaux; remparts.Regler(q, etat); Echanger(q.ouvrage == ClientCite.FORTERESSE ? chateau : enceinte, avant, q.vantaux); return true; }
        static void Echanger(List<(int rang, Batiment b)> pieces, Batiment avant, Batiment apres) { int k = pieces.FindIndex(p => p.b == avant); if (k < 0) throw new InvalidOperationException("un mur inconnu de la cité : " + avant.objet.name); pieces[k] = (pieces[k].rang, apres); }

        // Les éboulis s'en vont avec les vieux murs, quand l'enceinte change d'étape.
        void Abattre() { if (Chutes != null) Chutes.Oublier(); foreach (var p in pans) { foreach (var b in p.eboulis) ville.Retirer(b); p.eboulis.Clear(); } }

        // Ce qu'une réparation remonte : les modules tombés de chaque pan percé, à mesure que l'éboulis s'en va, dont les pierres resservent.
        IEnumerable<(int rang, Batiment b)> Remontees() { foreach (var p in pans) if (p.Perce) yield return (p.rang, remparts.Remonter(p)); }
        void Ramasser(float part) { float reste = math.saturate(1 - part / 0.55f); foreach (var p in pans) foreach (var b in p.eboulis) { b.objet.SetActive(reste > 0.02f); var e = b.objet.transform.localScale; b.objet.transform.localScale = new UnityEngine.Vector3(e.x, e.x * reste, e.z); } }
        // Là où une réparation travaille : du côté de la ville, devant chaque brèche.
        IEnumerable<(float2 a, float2 b)> Breches() { foreach (var p in pans) if (p.Perce) { float2 d = p.Sens * (Remparts.BRECHE / 2 + 5); yield return (p.Milieu - d, p.Milieu + d); } }
    }
}
