using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Montagne;
using Forge.Pont;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Par où l'on entre dans une place : une porte ouverte ou brisée, une brèche. Un point devant, un point derrière, et la place qu'on y a de part et d'autre ; le milieu de la ligne où l'on s'y joint,
    // en haut de l'éboulis ou au bout du passage, et vers où est la ville.
    public struct Entree { public bool breche; public int rang; public float2 dehors, dedans, ligne, vers; public float demi; }

    // La place d'un assaut telle que la foulent ceux qui s'y battent : ses chemins de ronde et leurs escaliers, ses portes, ses rues, et tout ce qui y arrête un homme. Un décor la
    // dresse ; elle ne sait ni qui l'attaque ni qui la tient. Ce qui s'y ouvre et s'y effondre lui vient du monde.
    public sealed class PlaceDeCombat : IDisposable
    {
        const int RAMPES_AU_PLUS = 768, BOSSES_AU_PLUS = 64; const float MARGE = 60, ENTRE_ESCALIERS = 26;
        public const float ESCALIER_LONG = 7.6f, ESCALIER_LARGE = 1.15f, PIED_D_ECHELLE = 2.3f; // d'un escalier, sa course au sol ; du pied d'une échelle, à combien du mur il se pose

        public readonly PlaceAssaillie Lue; public readonly Voirie Voirie; public readonly PanDeMur[] Pans; public readonly PorteDeMur[] Portes; // par rang du monde ; un pan trop court n'a pas de mur
        public readonly List<(int pan, float2 pied, float2 sens, float bas, float sommet)> Escaliers = new List<(int, float2, float2, float, float)>();
        public PlaceFoulee Foulee => foulee; public int Rampes => foulee.nombreDeRampes; public Rampe Rampe(int k) => foulee.rampes[k]; public Ronde Ronde(int pan) => foulee.rondes[pan];
        PlaceFoulee foulee; int fixes; readonly Func<IEnumerable<Emprise>> obstacles; readonly Func<float, float, float> sol;

        // `obstacles` : tout ce qui se dresse à l'instant où on le demande, les murs et les vantaux clos compris. `ponts` : le milieu d'un tablier, son cap, ses arches. `camp` : ce que l'assiégeant
        // a dressé chez lui, que rien ne change de tout l'assaut.
        public PlaceDeCombat(PlaceAssaillie lue, PanDeMur[] pans, PorteDeMur[] portes, Func<IEnumerable<Emprise>> obstacles, Func<float, float, float> sol, IEnumerable<PontDuSite> ponts, IEnumerable<Emprise> camp)
        {
            Lue = lue; Pans = pans; Portes = portes; this.obstacles = obstacles; this.sol = sol; Voirie = new Voirie(lue.Voies); if (pans.Length != lue.Pans.Length || portes.Length != lue.Portes.Length) throw new InvalidOperationException(pans.Length + " pans et " + portes.Length + " portes dressés pour " + lue.Pans.Length + " et " + lue.Portes.Length + " au monde");
            float2 bas = float.MaxValue, haut = float.MinValue; foreach (var p in lue.Contour) { bas = math.min(bas, new float2(p.x, p.y)); haut = math.max(haut, new float2(p.x, p.y)); } foulee.ville = Ecarts.Entre(bas - MARGE, haut + MARGE); foulee.camp = Ecarts.Autour(camp.ToArray()); foulee.presente = true;
            foulee.rampes = new NativeArray<Rampe>(RAMPES_AU_PLUS, Allocator.Persistent); foulee.bosses = new NativeArray<Bosse>(BOSSES_AU_PLUS, Allocator.Persistent);
            var dresses = obstacles().ToArray(); Etendre.Sur(foulee.ville, dresses, 0, foulee.ville.cases);

            var altitudes = new List<float>(); var rondes = new Ronde[pans.Length];
            for (int k = 0; k < pans.Length; k++)
            {
                var p = pans[k]; if (p == null) { rondes[k] = new Ronde { a = P(lue.Pans[k].A), sens = new float2(1, 0), dedans = new float2(0, 1), avant = -1, suivant = -1 }; continue; }
                var r = new Ronde { a = p.a, sens = p.Sens, dedans = p.Dedans, debut = p.debut, fin = p.Fin, premiere = altitudes.Count, escalier = foulee.nombreDeRampes, avant = -1, suivant = -1, milieu = p.Longueur / 2, breche = Remparts.BRECHE / 2 + 0.6f }; for (float s = p.debut; s < p.Fin + Forge.Bataille.Ronde.MAILLE; s += Forge.Bataille.Ronde.MAILLE) altitudes.Add(p.Chemin(math.min(s, p.Fin))); r.nombre = altitudes.Count - r.premiere;
                foreach (var (s0, vers) in Monter(p, dresses)) { float s1 = s0 + vers * ESCALIER_LONG; float2 pied = p.Ou(s0, Ouvrages.EPAISSEUR + ESCALIER_LARGE / 2), tete = p.Ou(s1, Ouvrages.EPAISSEUR + ESCALIER_LARGE / 2); var e = new Rampe { genre = GenreDeRampe.Escalier, pied = pied, haut = tete, bas = sol(pied.x, pied.y), sommet = p.Chemin(s1), ronde = k, levee = 1 }; Poser(e); Escaliers.Add((k, pied, p.Sens * vers, e.bas, e.sommet)); }
                r.escaliers = foulee.nombreDeRampes - r.escalier; rondes[k] = r;
            }
            // D'un pan au suivant, on passe par la tour ou par la porte qui les sépare.
            foulee.ferme = pans.Length == lue.Contour.Length;
            for (int k = 0; k < pans.Length; k++)
            {
                if (pans[k] == null) continue; int j = k + 1; while (j < pans.Length && pans[j] == null) j++; if (j == pans.Length) { if (!foulee.ferme) continue; j = 0; while (j < k && pans[j] == null) j++; if (j >= k) continue; }
                ref var ici = ref rondes[k]; ref var la = ref rondes[j]; const float milieu = 1.1f; float2 de = ici.Ou(ici.fin - 0.3f, milieu), a = la.Ou(la.debut + 0.3f, milieu); ici.suivant = la.avant = Poser(new Rampe { genre = GenreDeRampe.Passage, pied = de, haut = a, bas = pans[k].Chemin(ici.fin - 0.3f), sommet = pans[j].Chemin(la.debut + 0.3f), ronde = k, autre = j, levee = 1 });
            }
            fixes = foulee.nombreDeRampes;
            if (altitudes.Count == 0) altitudes.Add(0); foulee.altitudes = new NativeArray<float>(altitudes.ToArray(), Allocator.Persistent); foulee.rondes = new NativeArray<Ronde>(rondes, Allocator.Persistent);
            foreach (var p in ponts) { math.sincos(math.radians(p.Cap), out float s, out float c); foulee.bosses[foulee.nombreDeBosses++] = new Bosse { milieu = new float2(p.Milieu.x, p.Milieu.y), sens = new float2(c, -s), demi = new float2(p.Arches * Ouvrages.ARCHE / 2, 2.4f), niveau = p.Milieu.z }; }
            foreach (var p in pans) if (p != null && p.Perce) Percee(p);
        }
        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);
        public void Dispose() { foulee.Rendre(); foulee = default; }

        int Poser(Rampe r) { if (foulee.nombreDeRampes == RAMPES_AU_PLUS) return -1; foulee.rampes[foulee.nombreDeRampes] = r; return foulee.nombreDeRampes++; }
        // Le créneau d'un pan le plus proche de `s` mètres : il y en a deux par module. Une échelle ne s'appuie pas sur un merlon.
        public float Creneau(int pan, float s) { var p = Pans[pan]; float demi = p.pas / 2; return p.debut + (math.clamp(math.round((s - p.debut) / demi - 0.5f), 0, p.pieds.Length * 2 - 1) + 0.5f) * demi; }
        // Plus une échelle contre ses murs.
        public void Coucher() => foulee.nombreDeRampes = fixes;
        // Dresse une échelle contre ce pan, à `s` mètres de son début ; rend son rang, −1 quand il n'y en a plus la place.
        public int Dresser(int pan, float s)
        {
            var p = Pans[pan]; float2 pied = p.Ou(s, -PIED_D_ECHELLE), haut = p.Ou(s, Forge.Bataille.Ronde.PARAPET); return Poser(new Rampe { genre = GenreDeRampe.Echelle, pied = pied, haut = haut, bas = sol(pied.x, pied.y), sommet = p.Chemin(s), ronde = pan });
        }
        public void Lever(int rampe, float part) { var r = foulee.rampes[rampe]; r.levee = part; foulee.rampes[rampe] = r; }

        // Où tiennent les escaliers d'un pan : un tous les vingt-six mètres, contre sa face intérieure, là où ni une maison ni une porte ne les gêne, et hors de ce qu'emporterait une brèche.
        IEnumerable<(float s, int vers)> Monter(PanDeMur p, Emprise[] dresses)
        {
            float l = p.Fin - p.debut; int n = math.max(1, (int)math.round(l / ENTRE_ESCALIERS)), poses = 0; var autour = dresses.Where(e => e.Distance(p.Milieu) < l / 2 + 12).ToArray(); float milieu = p.Longueur / 2, garde = Remparts.BRECHE / 2 + 1.5f; var pris = new List<float2>();
            bool Libre(float s, int vers)
            {
                float a = math.min(s, s + vers * ESCALIER_LONG), b = math.max(s, s + vers * ESCALIER_LONG); if (a < p.debut + 0.6f || b > p.Fin - 0.6f || l > 34 && b > milieu - garde && a < milieu + garde) return false; foreach (var q in pris) if (b + 2 > q.x && a - 2 < q.y) return false;
                var place = new Emprise { origine = p.Ou(a, Ouvrages.EPAISSEUR + 0.12f), sens = p.Sens, bornes = new float4(-0.8f, 0, b - a + 0.8f, ESCALIER_LARGE) }; foreach (var e in autour) if (Emprise.Touchent(place, e)) return false; pris.Add(new float2(a, b)); return true;
            }
            for (int k = 0; k < n; k++)
            {
                float vise = p.debut + l * (k + 0.5f) / n; for (float ecart = 0; ecart < ENTRE_ESCALIERS / 2; ecart += 1.5f) { bool fait = false; foreach (int cote in new[] { 1, -1 }) foreach (int vers in new[] { 1, -1 }) if (!fait && Libre(vise + cote * ecart - vers * ESCALIER_LONG / 2, vers)) { fait = true; poses++; yield return (vise + cote * ecart - vers * ESCALIER_LONG / 2, vers); } if (fait) break; }
            }
            // Un mur que rien ne dessert ne se tiendrait pas : faute de place, un escalier gêne quand même.
            if (poses == 0 && l > ESCALIER_LONG + 1) yield return (p.debut + (l - ESCALIER_LONG) / 2, 1);
        }

        // ---------- Ce qui s'ouvre ----------

        // Quelque chose a changé autour de ce point : les distances s'y refont.
        public void Refaire(float2 ou, float rayon) { var v = foulee.ville; int2 bas = math.clamp((int2)((ou - rayon - v.coin) / Ecarts.MAILLE), 0, v.cases), haut = math.clamp((int2)((ou + rayon - v.coin) / Ecarts.MAILLE) + 1, 0, v.cases); float portee = rayon + Ecarts.PORTEE + 1; Etendre.Sur(v, obstacles().Where(e => e.Distance(ou) < portee * 1.5f).ToArray(), bas, haut); }

        void Percee(PanDeMur p) { if (foulee.nombreDeBosses < BOSSES_AU_PLUS) foulee.bosses[foulee.nombreDeBosses++] = new Bosse { milieu = p.Milieu, sens = p.Sens, demi = new float2(8.5f, 8.4f), eboulis = true }; int k = Array.IndexOf(Pans, p); var r = foulee.rondes[k]; r.perce = true; foulee.rondes[k] = r; }
        // Le monde dit que ce pan cède à ce pas : ceux qui sont au milieu s'en écartent.
        public void Menacer(int pan) { if (Pans[pan] == null || Pans[pan].Perce) return; var r = foulee.rondes[pan]; r.cede = true; foulee.rondes[pan] = r; }
        // Le décor vient de faire tomber ce pan : on passe par-dessus ce qu'il en reste.
        public void Percer(int pan) { var p = Pans[pan]; if (p == null) return; Percee(p); Refaire(p.Milieu, Remparts.BRECHE + 6); }
        // Le décor vient d'ouvrir, de clore ou de briser cette porte.
        public void Tourner(int porte) => Refaire(Portes[porte].Milieu, 9);

        // Par où l'on passe quand les portes et les pans sont dans cet état.
        public List<Entree> Entrees(EtatDePlace etat)
        {
            var l = new List<Entree>(); foreach (var d in etat.Degats) if (d.EstUnPan && d.Reste <= 0 && Pans[d.Rang] is PanDeMur p) l.Add(new Entree { breche = true, rang = d.Rang, dehors = p.Ou(p.Longueur / 2, -7.5f), dedans = p.Ou(p.Longueur / 2, 6), ligne = p.Ou(p.Longueur / 2, Ouvrages.EPAISSEUR / 2), vers = p.Dedans, demi = Remparts.BRECHE / 2 - 1.6f });
            for (int k = 0; k < Portes.Length; k++) { if (Portes[k] == null || Portes[k].ouvrage == ClientCite.FORTERESSE) continue; int rang = k; if (Array.IndexOf(etat.Ouvertes, rang) < 0 && !etat.Degats.Any(d => !d.EstUnPan && d.Rang == rang && d.Reste <= 0)) continue; float2 m = Portes[k].Milieu, n = Portes[k].Dehors; l.Add(new Entree { rang = k, dehors = m + n * (Ouvrages.PORTE_PROFONDE / 2 + 1.2f), dedans = m - n * (Ouvrages.PORTE_PROFONDE / 2 + 1.2f), ligne = m - n * (Ouvrages.PORTE_PROFONDE / 2 + 0.3f), vers = -n, demi = 1.15f }); }
            return l;
        }
    }
}
